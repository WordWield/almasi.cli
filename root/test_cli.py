# ==============================================================================
# TEST CLI
# ==============================================================================
# PURPOSE:
# Verify that the public class API is the only source of CLI commands.
#
# RESPONSIBILITY BOUNDARIES:
# Owns: Command binding and dispatch assertions.
# Delegates: Actual library acquisition and execution to loader tests.
# ==============================================================================

import io
import os
import sys
import tempfile
import unittest

from contextlib    import redirect_stdout, redirect_stderr
from unittest.mock import AsyncMock, Mock, patch
from types         import SimpleNamespace

from almasi                              import cli
from almasi._libraries                   import _Libraries
from almasi.cli.root.controllers.library import Library
from almasi.cli.root.controllers         import project as project_commands


_sample = Mock()


# Supply an additional public method without changing the dispatcher.
# ----------------------------------------------------------------------
def sample(self, name: str, arguments: list[str]):
	_sample(name=name, arguments=arguments)


class TestCli(unittest.TestCase):

	# ======================================================================
	# PUBLIC METHODS
	# ======================================================================

	# Bind names and preserve downstream flags and argument boundaries.
	# ----------------------------------------------------------------------
	def test_run(self):
		with patch.object(_Libraries, 'run') as run, redirect_stdout(io.StringIO()) as output:
			cli.Cli()._dispatch(['library', 'run', 'hub', 'demo', 'Word Wield', '--flag'])
			run.assert_called_once_with('hub', ['demo', 'Word Wield', '--flag'])

		assert output.getvalue().splitlines() == ['Running library: hub']

	# Test execution must use the library's existing test entry.
	# ----------------------------------------------------------------------
	def test_test(self):
		with patch.object(_Libraries, 'run') as run, redirect_stdout(io.StringIO()) as output:
			cli.Cli()._dispatch(['library', 'test', 'o'])
			run.assert_called_once_with('o', [], entry='root/test.py', cwd=_Libraries.get_path('o'))

		assert output.getvalue().splitlines() == ['Testing library: o']

	# New public methods automatically become commands with named binding.
	# ----------------------------------------------------------------------
	def test_public_api(self):
		_sample.reset_mock()

		with patch.object(Library, 'sample', sample, create=True):
			cli.Cli()._dispatch(['library', 'sample', 'value', '--flag'])

		_sample.assert_called_once_with(name='value', arguments=['--flag'])

	# Reject private methods before invoking any command.
	# ----------------------------------------------------------------------
	def test_private_api(self):
		with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
			cli.Cli()._dispatch(['library', '_dispatch'])

		self.assertEqual(error.exception.code, 2)

	# Derive help from the same public methods used for execution.
	# ----------------------------------------------------------------------
	def test_help(self):
		output = io.StringIO()

		with redirect_stdout(output), self.assertRaises(SystemExit) as error:
			cli.Cli()._dispatch(['--help'])

		self.assertEqual(error.exception.code, 0)
		self.assertIn('{library,platform,project}', output.getvalue())

	# Delegate the argument-free Platform command to the existing shared entry.
	# ----------------------------------------------------------------------
	def test_platform_start(self):
		with patch.dict(os.environ), patch.object(_Libraries, 'run') as run:
			cli.Cli()._dispatch(['platform', 'start'])
			run.assert_called_once_with('platform', [], entry='project_entry.py')
			assert os.environ['PYTHONSAFEPATH'] == '1'

		with patch.object(_Libraries, 'run') as run, redirect_stderr(io.StringIO()), \
			self.assertRaises(SystemExit) as error:
			cli.Cli()._dispatch(['platform', 'start', 'alice.demo'])

		assert error.exception.code == 2
		run.assert_not_called()

	# Discover project operations without invoking any lifecycle mechanism.
	# ----------------------------------------------------------------------
	def test_project_help(self):
		output = io.StringIO()

		with redirect_stdout(output), self.assertRaises(SystemExit) as error:
			cli.Cli()._dispatch(['project', '--help'])

		self.assertEqual(error.exception.code, 0)
		self.assertIn('{copy,delete,rename,start}', output.getvalue())

		output = io.StringIO()

		with redirect_stdout(output), self.assertRaises(SystemExit) as error:
			cli.Cli()._dispatch(['project', 'start', '--help'])

		assert error.exception.code == 0
		assert 'name [url]' in output.getvalue()

	# Delegate all project ownership operations and preserve the exec boundary.
	# ----------------------------------------------------------------------
	def test_project_commands(self):
		service = SimpleNamespace(prepare=AsyncMock(), rename=AsyncMock(), delete=AsyncMock(), copy=AsyncMock())
		libraries = SimpleNamespace(project=SimpleNamespace(services=SimpleNamespace(Project=service)))

		with tempfile.TemporaryDirectory() as directory:
			checkout = os.path.join(directory, 'alice.demo')
			service.prepare.return_value = checkout

			with (
				patch.object(project_commands, 'almasi', libraries),
				patch('os.chdir') as chdir,
				patch('os.execv') as execute
			):
				cli.Cli()._dispatch(['project', 'start', 'alice.demo'])
				service.prepare.assert_awaited_once_with('alice.demo')
				chdir.assert_called_once_with(checkout)
				execute.assert_called_once_with(
					sys.executable,
					[sys.executable, os.path.join(checkout, 'project.py'), 'alice.demo']
				)

				for url in ('http://localhost', 'http://localhost:56574', 'https://example.com'):
					service.prepare.reset_mock()
					chdir.reset_mock()
					execute.reset_mock()
					cli.Cli()._dispatch(['project', 'start', 'alice.demo', url])
					service.prepare.assert_awaited_once_with('alice.demo')
					chdir.assert_called_once_with(checkout)
					execute.assert_called_once_with(
						sys.executable,
						[sys.executable, os.path.join(checkout, 'project.py'), 'alice.demo', url]
					)

				service.prepare.reset_mock()
				chdir.reset_mock()
				execute.reset_mock()

				cli.Cli()._dispatch(['project', 'rename', 'alice.demo', 'alice.next'])
				service.rename.assert_awaited_once_with('alice.demo', 'alice.next')

				chdir.reset_mock()
				execute.reset_mock()
				for name, new_name in (('alice.demo', 'alice.rose'), ('alice.demo.weather', 'alice.rose.forecast')):
					cli.Cli()._dispatch(['project', 'copy', name, new_name])

				assert [call.args for call in service.copy.await_args_list] == [
					('alice.demo', 'alice.rose'),
					('alice.demo.weather', 'alice.rose.forecast')
				]
				chdir.assert_not_called()
				execute.assert_not_called()

				cli.Cli()._dispatch(['project', 'delete', 'alice.demo'])
				service.delete.assert_awaited_once_with('alice.demo')

				service.prepare.side_effect = ValueError('Invalid name')
				execute.reset_mock()
				chdir.reset_mock()

				with self.assertRaises(ValueError):
					cli.Cli()._dispatch(['project', 'start', 'demo'])

				self.assertEqual(service.prepare.await_count, 1)
				chdir.assert_not_called()
				execute.assert_not_called()

	# Reset is not part of the project lifecycle API.
	# ----------------------------------------------------------------------
	def test_project_reset_is_absent(self):
		with patch.object(_Libraries, 'run') as run, \
			redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
			cli.Cli()._dispatch(['project', 'reset', 'demo'])

		self.assertEqual(error.exception.code, 2)
		run.assert_not_called()
