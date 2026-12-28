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
import signal
import socket
import subprocess
import sys
import tempfile
import time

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
		assert '{start}' in result.stdout
		assert 'warn' not in result.stdout

		result = subprocess.run(cls._get_command('platform', '--help'), capture_output=True, text=True, timeout=60)
		assert result.returncode == 0, result.stderr
		assert '{start,tail}' in result.stdout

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
