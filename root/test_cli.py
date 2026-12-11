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
from unittest.mock import Mock, patch
from types import SimpleNamespace

from almasi                              import cli
from almasi._libraries                   import _Libraries
from almasi.cli.root.controllers.library import Library
from almasi.cli.root.controllers import project as project_commands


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
		with patch.object(_Libraries, 'run') as run:
			cli.Cli()._dispatch(['library', 'run', 'hub', 'demo', 'Word Wield', '--flag'])
			run.assert_called_once_with('hub', ['demo', 'Word Wield', '--flag'])

	# Test execution must use the library's existing test entry.
	# ----------------------------------------------------------------------
	def test_test(self):
		with patch.object(_Libraries, 'run') as run:
			cli.Cli()._dispatch(['library', 'test', 'o'])
			run.assert_called_once_with('o', [], entry='root/test.py', cwd=_Libraries.get_path('o'))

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
		self.assertIn('{library,project}', output.getvalue())

	# Discover project operations without invoking any lifecycle mechanism.
	# ----------------------------------------------------------------------
	def test_project_help(self):
		output = io.StringIO()

		with redirect_stdout(output), self.assertRaises(SystemExit) as error:
			cli.Cli()._dispatch(['project', '--help'])

		self.assertEqual(error.exception.code, 0)
		self.assertIn('{delete,list,rename,start}', output.getvalue())

	# Verify CLI operations against Git metadata and isolated local directories.
	# ----------------------------------------------------------------------
	def test_project_commands(self):
		git = Mock()
		service = Mock()
		libraries = SimpleNamespace(a=SimpleNamespace(services=SimpleNamespace(Git=git)),
			project=SimpleNamespace(services=SimpleNamespace(Project=service)))
		environment = {'ALMASI_USER': 'alice', 'ALMASI_CLOUD_OWNER': 'cloud',
			'ALMASI_TEMPLATE_OWNER': 'templates', 'GH_WORDWIELD_CLOUD_TOKEN': 'test-token'}
		git.list_remotes.return_value = {'alice.demo': None, 'alice.demo.weather': 'Weather',
			'alice.demo.calendar': 'Calendar', 'alice.empty': None, 'bob.demo.foreign': 'Foreign',
			'alice.demo.bad.extra': 'Invalid'}
		with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, environment), \
			patch.object(project_commands, 'almasi', libraries), \
			patch.dict(os.environ, {'HOME': directory}):
			output = io.StringIO()
			with redirect_stdout(output):
				cli.Cli()._dispatch(['project', 'list'])
			self.assertEqual(output.getvalue(), 'Project "demo"\n- calendar – Calendar\n- weather – Weather\n\nProject "empty"\n\n')
			cli.Cli()._dispatch(['project', 'delete', 'demo'])
			service.delete.assert_called_once_with('alice.demo')

			git.exists_remote.return_value = False
			git.is_cloned.return_value = False
			checkout = os.path.join(directory, 'almasi', 'projects', 'alice', 'demo', 'alice.demo')
			git.clone.side_effect = lambda owner, name, path, **kwargs: os.makedirs(path)
			git.get_remote.return_value = ('cloud', 'alice.demo')
			with patch('os.chdir') as chdir, patch('os.execv') as execute:
				cli.Cli()._dispatch(['project', 'start', 'demo'])
				chdir.assert_called_once_with(checkout)
				execute.assert_called_once_with(sys.executable, [sys.executable, os.path.join(checkout, 'project.py'), 'alice.demo'])
			git.create_remote.assert_called_once_with('cloud', 'alice.demo', from_owner='templates',
				from_name='almasi.project.template', token='test-token')
			git.clone.assert_called_once_with('cloud', 'alice.demo', checkout, token='test-token')

			cli.Cli()._dispatch(['project', 'rename', 'demo', 'next'])
			self.assertEqual({call.args for call in git.rename_remote.call_args_list}, {
				('cloud', 'alice.demo', 'alice.next'),
				('cloud', 'alice.demo.weather', 'alice.next.weather'),
				('cloud', 'alice.demo.calendar', 'alice.next.calendar')
			})
			self.assertTrue(os.path.isdir(os.path.join(directory, 'almasi', 'projects', 'alice', 'next', 'alice.next')))
			git.set_remote.assert_called_once_with(checkout, 'cloud', 'alice.next')

	# Reset is not part of the project lifecycle API.
	# ----------------------------------------------------------------------
	def test_project_reset_is_absent(self):
		with patch.object(_Libraries, 'run') as run, \
			redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
			cli.Cli()._dispatch(['project', 'reset', 'demo'])

		self.assertEqual(error.exception.code, 2)
		run.assert_not_called()
