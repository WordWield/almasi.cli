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
import socket
import sys
from contextlib import aclosing

from docker.errors import APIError

import almasi
from almasi import a


class Platform(a.Singleton):

	_DOCKER_MARKER = '/.dockerenv'             # Recognize the native container execution context.
	_ENGINE_SOCKET = '/var/run/docker.sock'   # Trusted root Engine access; never mount into Projects.
	_OWNER_LABEL   = 'almasi.platform.root'    # Require the owned native root identity on acquisition.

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
	_CONFLICT_ID = re.compile(r' by container "([a-f0-9]{64})"')  # Exact competing native identity.
	_COMMAND       = ['almasi', 'platform', 'start']  # Same CLI entry inside the container.
	_STREAMS       = ('stdout', 'stderr')     # Default terminal observation channels.
	_SYSCTLS       = {  # Prevent routing between the attached Project networks.
		'net.ipv4.ip_forward': '0', 'net.ipv6.conf.all.forwarding': '0'
	}
	_HEALTHCHECK   = (  # Verify the existing Discovery interface at the actual ingress address.
		'import json, socket, sys, urllib.request; '
		'host = socket.gethostbyname(socket.gethostname()); '
		'assert isinstance(json.load(urllib.request.urlopen(f"http://{host}:{sys.argv[1]}/api")), dict)'
	)
	_GIT_ENVIRONMENT = {  # Native Git authenticates private library reads through the existing gh helper.
		'GIT_CONFIG_COUNT'   : '2',
		'GIT_CONFIG_KEY_0'   : 'credential.https://github.com.helper',
		'GIT_CONFIG_VALUE_0' : '',
		'GIT_CONFIG_KEY_1'   : 'credential.https://github.com.helper',
		'GIT_CONFIG_VALUE_1' : '!gh auth git-credential',
		'GIT_TERMINAL_PROMPT': '0',
		'GH_PROMPT_DISABLED' : '1'
	}

	# ======================================================================
	# PRIVATE METHODS
	# ======================================================================

	# Provision the trusted root with its original absolute durable paths and native Engine access.
	# ----------------------------------------------------------------------
	async def _start_container(self, platform):
		name      = platform.Constants.PROJECT_NAME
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
				image = await a.Image.get(self._RUNTIME_IMAGE) or await a.Image.pull(
					self._RUNTIME_IMAGE, auth_config=self._IMAGE_AUTH)
				container = a.Container(
					name, image,
					entrypoint  = self._ENTRYPOINT,
					command     = self._COMMAND,
					working_dir = root,
					environment = {**self._RUNTIME_ENVIRONMENT, **self._GIT_ENVIRONMENT, 'HOME': home,
						'GH_TOKEN': token},
					volumes     = {
						directory: {'bind': directory, 'mode': 'rw'},
						self._ENGINE_SOCKET: {'bind': self._ENGINE_SOCKET, 'mode': 'rw'}
					},
					labels      = labels,
					init        = True,
					network     = 'bridge',
					sysctls     = self._SYSCTLS,
					healthcheck = {
						'test': ['CMD', 'python', '-c', self._HEALTHCHECK, str(port)],
						'interval': 10**9, 'timeout': 10**9, 'start_period': 180 * 10**9, 'retries': 1
					}
				)
				try:
					await container.create()
				except FileExistsError as error:
					cause = error.__cause__
					match = self._CONFLICT_ID.search(cause.explanation or '') if isinstance(cause, APIError) else None

					if match is not None:
						container = await a.Container.get(match[1], labels=labels)
						if container is None:
							raise error
					else:
						raise

			else:
				raise ValueError('Provide the approved read-only GH_TOKEN and a fixed Platform port')

		await container.start()

	# ======================================================================
	# PUBLIC METHODS
	# ======================================================================

	# Start the root application only inside Docker; otherwise start its independent native instance.
	# ----------------------------------------------------------------------
	async def start(self):
		'Start Platform in Docker; inside the container run the root application.'

		platform = almasi.platform
		result   = None

		if os.path.isfile(self._DOCKER_MARKER):
			result = await platform.start(platform.Constants.PROJECT_NAME,
				host=socket.gethostbyname(socket.gethostname()))
		else:
			await self._start_container(platform)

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
			async with aclosing(container.tail(*(streams or self._STREAMS))) as output:
				async for chunk in output:
					sys.stdout.buffer.write(chunk)
					sys.stdout.buffer.flush()
		else:
			raise RuntimeError('Platform container does not exist')
