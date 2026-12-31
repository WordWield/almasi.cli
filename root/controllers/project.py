# ==============================================================================
# PROJECT
# ==============================================================================
# PURPOSE:
# Manage independent Project containers through the trusted Platform boundary.
#
# RESPONSIBILITY BOUNDARIES:
# Owns: Native Project containers and their isolated network membership.
# Delegates: Application lifetime to Project, native attachment to Container.
# ==============================================================================

import asyncio
import os
import re
from contextlib import closing

import docker as docker_sdk
from docker.errors import APIError, NotFound
from docker.types import Mount

import almasi
from almasi import a


class Project(a.Singleton):

	_PROJECT_LABEL = 'almasi.platform.project'
	_ROOT_LABEL = 'almasi.platform.root'
	_INGRESS_LABEL = 'almasi.platform.ingress'
	_PREFIX = 'almasi-project-'
	_DRIVER = 'bridge'
	_CONFLICT_ID = re.compile(r' by container "([a-f0-9]{64})"')  # Exact competing native identity.
	_CAP_DROP = ['NET_RAW']

	_RUNTIME_IMAGE = 'python:3.11-bookworm'  # Official Python runtime with Git.
	_IMAGE_AUTH    = {'username': '', 'password': ''}  # Public image without host registry credentials.
	_RUNTIME_ENVIRONMENT = {  # Independent in-container library cache and unbuffered logs.
		'ALMASI_PATH': '/opt/almasi/libraries', 'PYTHONUNBUFFERED': '1'
	}
	_ENTRYPOINT = [  # Install the existing launcher only inside the native runtime.
		'sh', '-ec',
		'if ! command -v gh >/dev/null; then '
		'apt-get update && apt-get install -y --no-install-recommends gh && rm -rf /var/lib/apt/lists/*; fi; '
		'if ! command -v almasi >/dev/null; then python -m pip install --no-cache-dir almasi; fi; '
		'exec "$@"', 'almasi'
	]
	_LIBRARY_ENVIRONMENT_PREFIXES = (
		'GH_TOKEN', 'GH_PROMPT_DISABLED', 'GIT_CONFIG_', 'GIT_TERMINAL_PROMPT'
	)

	# ======================================================================
	# PRIVATE METHODS
	# ======================================================================

	# Inspect the acquired native instance without following its name.
	# ----------------------------------------------------------------------
	@staticmethod
	def _inspect_container(identifier, timeout):
		with closing(docker_sdk.from_env(timeout=timeout)) as client:
			try:
				state = client.api.inspect_container(identifier)
			except NotFound:
				state = None

		return state

	# Acquire or create only the network owned by this Project and ingress.
	# ----------------------------------------------------------------------
	@classmethod
	def _network(cls, name, labels, create):
		with closing(docker_sdk.from_env()) as client:
			try:
				network = client.networks.get(name)
			except NotFound:
				if not create:
					return None

				try:
					network = client.networks.create(name, driver=cls._DRIVER, labels=labels)
				except APIError as error:
					try:
						network = client.networks.get(name)
					except NotFound:
						raise error

			actual_labels = network.attrs.get('Labels') or {}
			if network.attrs['Driver'] != cls._DRIVER or not labels.items() <= actual_labels.items():
				raise ValueError('Project network ownership does not match')

		return network.id, actual_labels

	# Remove an empty network only while its native ownership still matches.
	# ----------------------------------------------------------------------
	@classmethod
	def _remove_network(cls, name, labels):
		with closing(docker_sdk.from_env()) as client:
			try:
				network = client.networks.get(name)
			except NotFound:
				return

			actual_labels = network.attrs.get('Labels') or {}
			if network.attrs['Driver'] != cls._DRIVER or not labels.items() <= actual_labels.items():
				raise ValueError('Project network ownership does not match')
			if network.attrs.get('Containers'):
				raise RuntimeError('Project network still has attached containers')

			network.remove()

	# Attach or release the trusted Platform and ingress from one Project network.
	# ----------------------------------------------------------------------
	async def _set_network(self, identity, is_adding, create=False):
		name      = self._PREFIX + identity
		root_name = almasi.platform.Constants.PROJECT_NAME

		if is_adding:
			ingress_name = almasi.platform.services.Traefik().name
			labels       = {self._PROJECT_LABEL: identity, self._INGRESS_LABEL: ingress_name}
			root = await a.Container.get(root_name, labels={self._ROOT_LABEL: root_name})
			ingress = await a.Container.get(ingress_name, labels={self._INGRESS_LABEL: ''})

			if root is None or ingress is None:
				raise RuntimeError('Platform and Traefik must be acquired before Project activation')

			network = await a.run_in_thread(self._network, name, labels, create)
			if network is None:
				return None

			network_id, _ = network
			await root.add_network(network_id)
			await ingress.add_network(network_id)
		else:
			network = await a.run_in_thread(self._network, name, {self._PROJECT_LABEL: identity}, False)
			if network is None:
				return None

			network_id, labels = network
			ingress_name = labels.get(self._INGRESS_LABEL)
			if not ingress_name:
				raise ValueError('Project network has no owned ingress')

			root = await a.Container.get(root_name, labels={self._ROOT_LABEL: root_name})
			ingress = await a.Container.get(ingress_name, labels={self._INGRESS_LABEL: ''})

			if root is not None:
				await root.remove_network(network_id)
			if ingress is not None:
				await ingress.remove_network(network_id)

			await a.run_in_thread(self._remove_network, name, labels)

		return network_id

	# Validate the acquired deployment before delegating readiness to Container.
	# ----------------------------------------------------------------------
	async def _start_existing(self, container, identity, network_id, is_restoring=False):
		constants = almasi.platform.Constants
		state     = await a.run_in_thread(self._inspect_container, container.id, constants.REQUEST_TIMEOUT)

		if state is not None:
			running = state['State']['Running']
			if running or (not is_restoring and state['State']['Status'] == 'created'):
				network_name = self._PREFIX + identity
				networks     = state['NetworkSettings']['Networks'] or {}
				network      = networks.get(network_name)

				if (state['HostConfig']['NetworkMode'] == network_id and set(networks) <= {network_name}
						and (network is None or network['NetworkID'] in ('', network_id))
						and (not running or network is not None and network['NetworkID'] == network_id)):
					try:
						_, result, _, _ = state['Config']['Cmd'][-4:]
					except (IndexError, TypeError, ValueError):
						raise RuntimeError('Project container command is invalid') from None

					try:
						async with asyncio.timeout(constants.START_TIMEOUT):
							await container.start()
					except TimeoutError as error:
						if not running:
							raise FileExistsError('Competing Project did not become ready') from error
						raise

					if not running:
						state    = await a.run_in_thread(self._inspect_container, container.id, constants.REQUEST_TIMEOUT)
						networks = state['NetworkSettings']['Networks'] if state is not None else {}
						if set(networks) != {network_name} or networks[network_name]['NetworkID'] != network_id:
							raise RuntimeError('Project container is not isolated')
				else:
					raise RuntimeError('Project container is not isolated')
			else:
				raise RuntimeError('Project container is not running')
		else:
			raise FileExistsError('Competing Project execution changed')

		return result

	# Provision an independent Project and wait for its native health.
	# ----------------------------------------------------------------------
	async def _create_container(self, name, user, project_dir, url, host, port, network_id):
		constants = almasi.platform.Constants
		_, _, _, configuration, _ = user.get_configuration()

		if not os.path.isfile(configuration) or os.listdir(os.path.dirname(configuration)) != [
			os.path.basename(configuration)
		]:
			raise ValueError('Expected only the private .env in the user configuration directory')

		host = host or constants.PROJECT_LISTENER_HOST
		port = port or constants.PROJECT_PORT.split('/')[0]
		environment = {
			key: value for key, value in os.environ.items()
			if key.startswith(self._LIBRARY_ENVIRONMENT_PREFIXES)
		}

		image = await a.Image.get(self._RUNTIME_IMAGE) or await a.Image.pull(
			self._RUNTIME_IMAGE, auth_config=self._IMAGE_AUTH)
		container = a.Container(
			self._PREFIX + name, image,
			entrypoint = self._ENTRYPOINT,
			command = ['almasi', 'project', 'start', name, url, host, port],
			working_dir = constants.RUNTIME_ROOT,
			environment = {**environment, **self._RUNTIME_ENVIRONMENT},
			network = network_id,
			cap_drop = self._CAP_DROP,
			labels = {self._PROJECT_LABEL: name, **almasi.platform.services.Traefik.get_labels(url)},
			mounts = [
				Mount(constants.RUNTIME_ROOT, project_dir, type='bind'),
				Mount(os.path.join(constants.RUNTIME_ROOT, '.secrets'),
					os.path.dirname(configuration), type='bind', read_only=True)
			],
			init = True,
			healthcheck = {
				'test': ['CMD', 'python', '-c',
					f'import http.client, json, sys; c = http.client.HTTPConnection("127.0.0.1", {port}, timeout={constants.REQUEST_TIMEOUT}); '
					f'c.request("GET", {almasi.http.services.Discovery.ADDRESS!r}); r = c.getresponse(); '
					'sys.exit(not (r.status == 200 and isinstance(json.load(r), dict)))'],
				'interval': 10**9, 'timeout': constants.REQUEST_TIMEOUT * 10**9,
				'start_period': constants.START_TIMEOUT * 10**9, 'retries': 1
			}
		)

		try:
			await container.create()
		except FileExistsError as error:
			cause = error.__cause__
			match = self._CONFLICT_ID.search(cause.explanation or '') if isinstance(cause, APIError) else None
			if match is not None:
				container = await a.Container.get(match[1], labels={self._PROJECT_LABEL: name})
				if container is not None:
					result = await self._start_existing(container, name, network_id)
				else:
					raise error
			else:
				raise
		else:
			try:
				async with asyncio.timeout(constants.START_TIMEOUT):
					await container.start()
			except RuntimeError:
				state = await a.run_in_thread(self._inspect_container, container.id, constants.REQUEST_TIMEOUT)
				if state is not None and state['State']['Status'] == 'created':
					await container.destroy()
				raise

			result = url

		return result

	# Start an existing Project or create one when an assigned URL is supplied.
	# ----------------------------------------------------------------------
	async def _start_container(self, name, url=None, host=None, port=None):
		try:
			user_name, key = name.split('.')
		except ValueError:
			raise ValueError('Expected a full user.project identity') from None

		user = almasi.auth.services.User.get(name=user_name)
		if user is None:
			raise FileNotFoundError(name)

		project_dir = user.get_project_dir(key)
		if not os.path.isdir(project_dir):
			raise FileNotFoundError(name)

		container = await a.Container.get(
			self._PREFIX + name, labels={self._PROJECT_LABEL: name}
		)
		if container is None and url is None:
			raise FileNotFoundError(name)

		network_id = await self._set_network(name, True, create=url is not None)
		if network_id is None:
			raise FileNotFoundError(self._PREFIX + name)

		if container is not None:
			try:
				return await self._start_existing(container, name, network_id, is_restoring=url is None)
			except (RuntimeError, TimeoutError):
				if url is None:
					raise
				await container.destroy()

		if url is None:
			raise FileNotFoundError(name)

		return await self._create_container(name, user, project_dir, url, host, port, network_id)

	# Remove the acquired Project and its now-empty owned network.
	# ----------------------------------------------------------------------
	async def _stop_container(self, name):
		container = await a.Container.get(
			self._PREFIX + name, labels={self._PROJECT_LABEL: name}
		)
		if container is not None:
			await container.destroy()

		await self._set_network(name, False)

	# ======================================================================
	# PUBLIC METHODS
	# ======================================================================

	# Start the application inside Project, or its native container from Platform.
	# ----------------------------------------------------------------------
	async def start(
		self,
		name : str,        # Full user.project identity.
		url  : str = None, # Optional public HTTP(S) URL.
		host : str = None, # Optional listener host.
		port : int = None  # Optional listener port.
	):
		'''Inside Project, start its application. From Platform, restore an existing
		container without a URL, or provision one with an assigned URL. Native
		readiness is awaited and the actual assigned URL is returned to Platform.'''

		application = self.__app__
		if isinstance(application, type(almasi.platform)):
			result = await self._start_container(name, url, host, port)
		else:
			if isinstance(application, type(almasi.project)):
				result = await almasi.project.start(name, url, host, port)
			else:
				raise RuntimeError('Native Project lifecycle requires the active Platform application')

		return result

	# Stop the native Project and release its owned network without deleting data.
	# ----------------------------------------------------------------------
	async def stop(
		self,
		name : str  # Full user.project identity.
	) -> None:
		'''Remove a managed Project container and its owned network, preserving data.'''

		application = self.__app__
		is_project = (
			isinstance(application, type(almasi.project))
			and not isinstance(application, type(almasi.platform))
		)
		if not (is_project and os.path.exists('/.dockerenv')):
			await self._stop_container(name)
		else:
			raise RuntimeError('Project applications cannot control Docker Engine')
