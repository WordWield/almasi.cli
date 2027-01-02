# ==============================================================================
# PLATFORM
# ==============================================================================
# PURPOSE:
# Start the root Platform.
#
# RESPONSIBILITY BOUNDARIES:
# Owns: Root physical startup and terminal log commands.
# Delegates: Native lifetime to Container and internal application lifetime to Platform.
# ==============================================================================

import os
import re
import shutil
import socket
import subprocess
import sys
from contextlib   import aclosing
from urllib.parse import urlsplit

from docker.errors import APIError

import almasi
from almasi import a, cli


class Platform(a.Singleton):

	_DOCKER_MARKER = '/.dockerenv'             # Recognize the native container execution context.
	_ENGINE_SOCKET = '/var/run/docker.sock'   # Trusted root Engine access; never mount into Projects.
	_OWNER_LABEL   = 'almasi.platform.root'    # Require the owned native root identity on acquisition.

	_CONFLICT_ID = re.compile(r' by container "([a-f0-9]{64})"')  # Exact competing native identity.
	_COMMAND       = ['almasi', 'platform', 'start']  # Same CLI entry inside the container.
	_STREAMS       = ('stdout', 'stderr')     # Default terminal observation channels.
	_CA_DIRECTORY  = ('.secrets', 'ca')      # Private authority mount in the root container.
	_CA_FILES      = ('rootCA.pem', 'rootCA-key.pem')  # Existing trusted mkcert authority.
	_TLS_PACKAGES  = ('mkcert', 'openssl')   # Native issuer and certificate verification.
	_SYSCTLS       = {  # Prevent routing between the attached Project networks.
		'net.ipv4.ip_forward': '0', 'net.ipv6.conf.all.forwarding': '0'
	}

	# ======================================================================
	# PRIVATE METHODS
	# ======================================================================

	# Provision the trusted root with its original absolute durable paths and native Engine access.
	# ----------------------------------------------------------------------
	async def _start_container(self, platform, name, url):
		labels    = {self._OWNER_LABEL: name}
		container = await a.Container.get(name, labels=labels)

		if container is None:
			home      = os.path.realpath(os.path.expanduser('~'))
			root      = os.path.realpath(os.path.expanduser(platform.Constants.PROJECT_DIRECTORY))
			directory = os.path.dirname(root)
			settings  = platform.Constants.read(os.path.join(root, '.secrets', '.env'))
			port      = int(settings.get('PORT', platform.Constants.PORT))
			token     = os.environ.get('GH_TOKEN')

			if a.services.Git.is_valid_token(token) and 0 < port < 65536:
				volumes = {
					directory: {'bind': directory, 'mode': 'rw'},
					self._ENGINE_SOCKET: {'bind': self._ENGINE_SOCKET, 'mode': 'rw'}
				}
				if urlsplit(settings.get('PLATFORM_URL', platform.Constants.PLATFORM_URL)).scheme == 'https':
					result = await a.run_in_thread(subprocess.run, ['mkcert', '-CAROOT'],
						check=True, capture_output=True, text=True, timeout=platform.Constants.REQUEST_TIMEOUT)
					ca = os.path.realpath(result.stdout.strip())

					if result.stdout.strip() and all(os.path.isfile(os.path.join(ca, name))
						for name in self._CA_FILES):
						volumes[ca] = {'bind': os.path.join(root, *self._CA_DIRECTORY), 'mode': 'ro'}
					else:
						raise FileNotFoundError('Install a trusted local mkcert CA before starting HTTPS Platform')

				image = await a.Image.get(cli.runtime['IMAGE']) or await a.Image.pull(
					cli.runtime['IMAGE'], auth_config=cli.runtime['IMAGE_AUTH'])
				container = a.Container(
					name, image,
					entrypoint  = cli.runtime['ENTRYPOINT'],
					command     = [*self._COMMAND, name, url or ''],
					working_dir = root,
					environment = {**cli.runtime['ENVIRONMENT'], 'HOME': home,
						'GH_TOKEN': token, 'FORCE_COLOR': os.environ.get('FORCE_COLOR',
						'1' if sys.stderr.isatty() else '0')},
					volumes     = volumes,
					labels      = labels,
					init        = True,
					network     = 'bridge',
					sysctls     = self._SYSCTLS
				)
				try:
					await container.create()
				except FileExistsError as error:
					cause = error.__cause__
					match = self._CONFLICT_ID.search(cause.explanation or '') if isinstance(cause, APIError) else None

					if match is not None:
						container = await a.Container.get(match[1], labels=labels,
							timeout=platform.Constants.START_TIMEOUT)
						if container is None:
							raise error
					else:
						raise

			else:
				raise ValueError('Provide the approved read-only GH_TOKEN and a fixed Platform port')

		output_future = a.Thread.get_current().run(self._tail, container, self._STREAMS)
		try:
			lifetime_future = await container.start()
		except BaseException:
			try:
				await container.stop()
			finally:
				await output_future.acancel()
			raise

		return lifetime_future

	# Preserve each native stream's terminal destination.
	# ----------------------------------------------------------------------
	async def _write_stream(self, container, stream):
		async with aclosing(container.tail(stream)) as output:
			async for chunk in output:
				target = getattr(sys, stream).buffer
				target.write(chunk)
				target.flush()

	# Follow the requested channels using the same observation for start and tail.
	# ----------------------------------------------------------------------
	async def _tail(self, container, streams):
		if set(streams) <= set(self._STREAMS):
			done_futures, _ = await a.await_all(*(self._write_stream(container, stream) for stream in set(streams)),
				cancel_on_error=True)
			for output_future in done_futures:
				await output_future
		else:
			raise ValueError('Expected stdout and/or stderr')

	# ======================================================================
	# PUBLIC METHODS
	# ======================================================================

	# Start the root application only inside Docker; otherwise start its independent native instance.
	# ----------------------------------------------------------------------
	async def start(
		self,
		name : str = None,  # Configured root identity; omit to use Constants.
		url  : str = None   # Optional public HTTP(S) URL.
	):
		'Start Platform in Docker; inside the container run the root application.'

		platform = almasi.platform
		name     = platform.Constants.PROJECT_NAME if name is None else name
		result   = None

		if name == platform.Constants.PROJECT_NAME:
			if os.path.isfile(self._DOCKER_MARKER):
				root     = os.path.realpath(os.path.expanduser(platform.Constants.PROJECT_DIRECTORY))
				settings = platform.Constants.read(os.path.join(root, '.secrets', '.env'))

				if urlsplit(settings.get('PLATFORM_URL', platform.Constants.PLATFORM_URL)).scheme == 'https':
					ca = os.path.join(root, *self._CA_DIRECTORY)

					if all(os.path.isfile(os.path.join(ca, name)) for name in self._CA_FILES):
						if not all(shutil.which(package) for package in self._TLS_PACKAGES):
							for command in (['apt-get', 'update'],
								['apt-get', 'install', '-y', '--no-install-recommends', *self._TLS_PACKAGES]):
								await a.run_in_thread(subprocess.run, command, check=True,
									timeout=platform.Constants.BUILD_TIMEOUT)
					else:
						raise FileNotFoundError('Trusted mkcert CA mount is missing; recreate the root container')

				result = await platform.start(name, url or None,
					host=socket.gethostbyname(socket.gethostname()))
			else:
				result = await self._start_container(platform, name, url)
		else:
			raise ValueError('Expected the configured Platform identity')

		return result

	# Observe the owned Platform's native output without changing its lifetime.
	# ----------------------------------------------------------------------
	async def tail(
		self,
		streams : list[str]  # Native stdout/stderr channels; omit for both.
	) -> None:
		'Follow Platform logs; Ctrl+C ends observation only.'

		name      = almasi.platform.Constants.PROJECT_NAME
		container = await a.Container.get(name, labels={self._OWNER_LABEL: name})

		if container is not None:
			await self._tail(container, streams or self._STREAMS)
		else:
			raise RuntimeError('Platform container does not exist')
