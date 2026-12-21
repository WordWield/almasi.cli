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

import os
import signal
import subprocess
import sys
import tempfile
import time

from almasi            import cli
from almasi._libraries import _Libraries


class TestCli(cli.Tester):

	# ======================================================================
	# PRIVATE METHODS
	# ======================================================================

	# Execute a real CLI process against the installed candidate library.
	# ----------------------------------------------------------------------
	@staticmethod
	def _get_command(*arguments):
		return [sys.executable, os.path.join(_Libraries.get_path('cli'), 'cli.py'), *arguments]

	# ======================================================================
	# PUBLIC METHODS
	# ======================================================================

	# Verify native controller discovery and exclude inherited diagnostics.
	# ----------------------------------------------------------------------
	@classmethod
	def test_help(cls):
		result = subprocess.run(cls._get_command('--help'), capture_output=True, text=True, timeout=60)
		assert result.returncode == 0, result.stderr
		assert 'library' in result.stdout and 'platform' in result.stdout and 'project' in result.stdout

		result = subprocess.run(cls._get_command('project', '--help'), capture_output=True, text=True, timeout=60)
		assert result.returncode == 0, result.stderr
		assert '{start}' in result.stdout
		assert 'warn' not in result.stdout

	# Verify finite and returned-Future commands through actual process termination.
	# ----------------------------------------------------------------------
	@classmethod
	def test_dispatch(cls):
		path = os.path.join(cli.controllers.get_path(), 'lifetime_probe.py')
		assert not os.path.exists(path)

		try:
			cli.controllers.write('lifetime_probe.py', '''
from almasi import a


class LifetimeProbe(a.Module):

	def echo(self, name: str, arguments: list[str]):
		print(name, arguments)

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

						with open(marker) as file:
							assert file.read() == 'ready closed'
					finally:
						if process.poll() is None:
							process.kill()
							process.communicate()
		finally:
			if os.path.exists(path):
				os.remove(path)
