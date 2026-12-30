# ==============================================================================
# TEST CLI
# ==============================================================================
# PURPOSE:
# Verify reflected commands and actual process lifetime through the CLI entry.
#
# RESPONSIBILITY BOUNDARIES:
# Owns: Command binding, process signals and retirement assertions.
# Delegates: Execution and cancellation to the native CLI and Core.
# ==============================================================================

import errno
import os
import runpy
import signal
import socket
import subprocess
import sys
import tempfile
import time
from unittest.mock import AsyncMock, Mock, patch

import almasi
from almasi            import a, cli
from almasi._libraries import _Libraries


class TestCli(cli.Tester):

	# ======================================================================
	# PRIVATE METHODS
	# ======================================================================

	# Execute a real CLI process against the installed candidate library.
	# ----------------------------------------------------------------------
	@staticmethod
	def _get_command(*arguments):
		return [sys.executable, os.path.join(_Libraries.get_path('cli'), 'main.py'), *arguments]

	# ======================================================================
	# PUBLIC METHODS
	# ======================================================================

	# Verify native controller discovery and exclude inherited diagnostics.
	# ----------------------------------------------------------------------
	@classmethod
	def test_help(cls):
		controllers = dict(cli.controllers.view_modules(a.Singleton).items())
		assert controllers['platform'] is cli.controllers.Platform
		assert controllers['project'] is cli.controllers.Project
		assert controllers['lib'] is cli.controllers.Lib

		result = subprocess.run(cls._get_command('--help'), capture_output=True, text=True, timeout=60)
		assert result.returncode == 0, result.stderr
		assert 'lib' in result.stdout and 'library' not in result.stdout
		assert 'platform' in result.stdout and 'project' in result.stdout

		result = subprocess.run(cls._get_command('lib', '--help'), capture_output=True, text=True, timeout=60)
		assert result.returncode == 0, result.stderr
		assert '{run,test}' in result.stdout

		result = subprocess.run(cls._get_command('library', '--help'), capture_output=True, text=True, timeout=60)
		assert result.returncode == 2 and 'invalid choice' in result.stderr

		result = subprocess.run(cls._get_command('project', '--help'), capture_output=True, text=True, timeout=60)
		assert result.returncode == 0, result.stderr
		assert '{start,stop}' in result.stdout
		assert 'warn' not in result.stdout

		result = subprocess.run(cls._get_command('platform', '--help'), capture_output=True, text=True, timeout=60)
		assert result.returncode == 0, result.stderr
		assert '{start,tail}' in result.stdout

	# Preserve Project and Platform ownership through the CLI application extension.
	# ----------------------------------------------------------------------
	@classmethod
	async def test_project_start_context(cls):
		controller = cli.controllers.Project
		name = 'alice.demo'
		url = 'http://alice-demo.localhost/'
		platform_cli = almasi.platform.extend('cli')
		project_cli = almasi.project.extend('cli')

		with (
			patch.object(type(a), '__app__', platform_cli),
			patch.object(controller, '_start_container', AsyncMock(return_value=url)) as started
		):
			assert await controller.start(name, url) == url
			started.assert_awaited_once_with(name, url, None, None)

		with (
			patch.object(type(a), '__app__', project_cli),
			patch.object(almasi.project, 'start', AsyncMock(return_value=None)) as started
		):
			assert await controller.start(name, url) is None
			started.assert_awaited_once_with(name, url, None, None)

		with (
			patch.object(type(a), '__app__', project_cli),
			patch('os.path.exists', return_value=True)
		):
			try:
				await controller.stop(name)
			except RuntimeError as error:
				assert str(error) == 'Project applications cannot control Docker Engine'
			else:
				assert False, 'Project application was allowed to control Docker Engine'

		with (
			patch.object(type(a), '__app__', platform_cli),
			patch.object(controller, '_stop_container', AsyncMock()) as stopped
		):
			await controller.stop(name)
			stopped.assert_awaited_once_with(name)

		entry       = os.path.join(os.path.dirname(cli.join()), 'main.py')
		path_exists = os.path.exists
		with (
			patch.object(type(a), '__app__', None),
			patch.object(almasi.project, 'extend',
				side_effect=lambda value: setattr(type(a), '__app__', project_cli)) as extended,
			patch.object(controller, '_stop_container', AsyncMock()) as stopped,
			patch('os.path.exists', side_effect=lambda path: path == '/.dockerenv' or path_exists(path)),
			patch.object(sys, 'argv', [entry, 'project', 'stop', name])
		):
			try:
				runpy.run_path(entry, run_name='__main__')
			except SystemExit as error:
				assert error.code == 1
			else:
				assert False, 'Project stop command did not reject Engine access'

			extended.assert_called_once_with('cli')
			stopped.assert_not_awaited()

	# Recover only an owned native name conflict and preserve a vanished conflict.
	# ----------------------------------------------------------------------
	@classmethod
	async def test_platform_create_conflict(cls):
		with tempfile.TemporaryDirectory() as directory:
			constants = Mock()
			constants.PROJECT_NAME      = 'platform-conflict'
			constants.PROJECT_DIRECTORY = directory
			constants.BUILD_OWNER       = 'WordWield'
			constants.PORT              = 8080
			constants.read.return_value  = {'PORT': '8080'}
			platform = Mock(Constants=constants)
			labels = {'almasi.platform.root': constants.PROJECT_NAME}

			for should_recover in (True, False):
				existing = Mock()
				existing.start = AsyncMock()
				recovered = existing if should_recover else None
				error = FileExistsError('Native container name conflict')
				container = Mock()
				container.create = AsyncMock(side_effect=error)
				container.start  = AsyncMock()
				container_type = Mock(return_value=container)
				container_type.get = AsyncMock(side_effect=[None, recovered])
				docker = Mock(Container=container_type)

				with (
					patch.object(almasi, 'platform', platform, create=True),
					patch.object(almasi, 'docker', docker, create=True),
					patch.object(a.services.Git, 'is_valid_token', return_value=True),
					patch.object(type(cli.controllers.Platform), '_DOCKER_MARKER', os.path.join(directory, 'absent')),
					patch.dict(os.environ, {'HOME': directory, 'GH_TOKEN': 'test-read-token'})
				):
					if recovered is not None:
						assert await cli.controllers.Platform.start() is None
					else:
						try:
							await cli.controllers.Platform.start()
						except FileExistsError as actual:
							assert actual is error
						else:
							assert False, 'Missing native container hid the original conflict'

				assert container_type.get.await_count == 2
				assert all(
					call.args == (constants.PROJECT_NAME,) and call.kwargs == {'labels': labels}
					for call in container_type.get.await_args_list
				)
				assert container.create.await_count == 1
				assert container.start.await_count == 0
				assert existing.start.await_count == (1 if recovered is not None else 0)

	# Observe only the identified competing Project, without activating its preparation.
	# ----------------------------------------------------------------------
	@classmethod
	async def test_project_waits_for_native_preparation(cls):
		controller = cli.controllers.Project
		identity   = 'alice.probe'
		identifier = 'a' * 64
		network_id = 'b' * 64
		url        = 'https://probe.example.com'
		labels     = {'almasi.platform.project': identity}
		created    = {'State': {'Status': 'created', 'Running': False}}
		running    = {
			'State': {'Status': 'running', 'Running': True, 'StartedAt': 'generation-one'},
			'NetworkSettings': {'Networks': {'almasi-project-' + identity: {'NetworkID': network_id}}},
			'HostConfig': {'NetworkMode': network_id},
			'Config': {'Cmd': [identity, url, '0.0.0.0', '80']}
		}

		container = Mock(id=identifier, start=AsyncMock())
		docker    = Mock(Container=Mock(get=AsyncMock(return_value=container)))
		constants = Mock(START_TIMEOUT=5, REQUEST_TIMEOUT=1)
		platform  = Mock(Constants=constants)

		with (
			patch.object(almasi, 'platform', platform, create=True),
			patch.object(almasi, 'docker', docker, create=True),
			patch.object(controller, '_POLL_INTERVAL', 0.01),
			patch.object(controller, '_inspect_container', side_effect=[None, created, running, running]) as inspected
		):
			assert await controller._start_existing(identifier, identity, network_id) == url
			assert inspected.call_count == 4
			assert all(call.args == (identifier, 1) for call in inspected.call_args_list)
			docker.Container.get.assert_awaited_once_with(identifier, labels=labels)
			container.start.assert_awaited_once()

		container.start.reset_mock()
		docker.Container.get.reset_mock()
		constants.START_TIMEOUT = 0.05

		with (
			patch.object(almasi, 'platform', platform, create=True),
			patch.object(almasi, 'docker', docker, create=True),
			patch.object(controller, '_POLL_INTERVAL', 0.01),
			patch.object(controller, '_inspect_container', return_value=created)
		):
			try:
				await controller._start_existing(identifier, identity, network_id)
			except FileExistsError as error:
				assert isinstance(error.__cause__, TimeoutError)
			else:
				assert False, 'Incomplete native preparation must not be started or replaced'

			docker.Container.get.assert_not_awaited()
			container.start.assert_not_awaited()

		constants.START_TIMEOUT = 5
		container.start.side_effect = TimeoutError()

		with (
			patch.object(almasi, 'platform', platform, create=True),
			patch.object(almasi, 'docker', docker, create=True),
			patch.object(controller, '_POLL_INTERVAL', 0.01),
			patch.object(controller, '_inspect_container', side_effect=[created, running, running])
		):
			try:
				await controller._start_existing(identifier, identity, network_id)
			except FileExistsError as error:
				assert isinstance(error.__cause__, TimeoutError)
			else:
				assert False, 'A competing readiness timeout must not authorize replacement'

	# Verify finite and returned-Future commands through actual process termination.
	# ----------------------------------------------------------------------
	@classmethod
	def test_dispatch(cls):
		path = os.path.join(cli.controllers.get_path(), 'lifetime_probe.py')
		assert not os.path.exists(path)

		try:
			cli.controllers.write('lifetime_probe.py', '''
import socket

from almasi import a


class LifetimeProbe(a.Singleton):

	def echo(self, name: str, arguments: list[str]):
		print(name, arguments)

	def bind(self, port: int):
		try:
			with socket.create_server(('127.0.0.1', port)):
				print('bound')
		except OSError:
			try:
				raise SystemExit(3)
			except SystemExit as error:
				raise RuntimeError('HTTP server startup failed: 3') from error

	async def wait(self, path: str):
		return a.Thread.get_current().run(self._hold, path)

	async def _hold(self, path):
		with open(path, 'w') as file:
			file.write('ready')

		try:
			await a.Future()
		finally:
			with open(path, 'a') as file:
				file.write(' closed')
''')
			result = subprocess.run(cls._get_command('lifetime_probe', 'echo', 'name', '--flag'),
				capture_output=True, text=True, timeout=60)
			assert result.returncode == 0, result.stderr
			assert "name ['--flag']" in result.stdout

			with tempfile.TemporaryDirectory() as directory, socket.create_server(('127.0.0.1', 0)) as listener:
				port = listener.getsockname()[1]
				result = subprocess.run(cls._get_command('lifetime_probe', 'bind', str(port)),
					capture_output=True, text=True, timeout=60, env={**os.environ, 'TMPDIR': directory})
				assert result.returncode == 1, result.stderr
				assert 'Error:' in result.stderr and os.strerror(errno.EADDRINUSE) in result.stderr
				assert 'Traceback' not in result.stderr, result.stderr
				assert 'Details:' in result.stderr, result.stderr
				path_to_log = result.stderr.split('Details: ', 1)[1].splitlines()[0]
				assert os.path.commonpath([os.path.realpath(directory), os.path.realpath(path_to_log)]) == (
					os.path.realpath(directory)
				)
				assert not os.stat(os.path.dirname(path_to_log)).st_mode & 0o077

				with open(path_to_log, encoding='utf-8') as file:
					log = file.read()

				assert 'Traceback' in log and 'OSError' in log and 'SystemExit: 3' in log
				assert 'RuntimeError: HTTP server startup failed: 3' in log
				print(result.stderr, end='')

			result = subprocess.run(cls._get_command('lifetime_probe', 'bind', 'invalid'),
				capture_output=True, text=True, timeout=60)
			assert result.returncode == 2 and 'usage:' in result.stderr
			assert 'Details:' not in result.stderr

			for sig in (signal.SIGINT, signal.SIGTERM):
				with tempfile.TemporaryDirectory() as directory:
					marker = os.path.join(directory, 'state')
					process = subprocess.Popen(cls._get_command('lifetime_probe', 'wait', marker),
						stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

					try:
						deadline = time.monotonic() + 60

						while not os.path.exists(marker) and process.poll() is None and time.monotonic() < deadline:
							time.sleep(0.02)

						assert os.path.exists(marker)
						assert process.poll() is None
						process.send_signal(sig)
						stdout, stderr = process.communicate(timeout=10)
						assert process.returncode == 0, stderr
						assert 'Details:' not in stderr and 'Traceback' not in stderr

						with open(marker) as file:
							assert file.read() == 'ready closed'
					finally:
						if process.poll() is None:
							process.kill()
							process.communicate()
		finally:
			if os.path.exists(path):
				os.remove(path)
