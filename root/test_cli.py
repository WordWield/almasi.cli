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

import asyncio
import io
import unittest

from contextlib    import redirect_stdout, redirect_stderr
from unittest.mock import AsyncMock, Mock, patch
from types         import SimpleNamespace

from almasi                              import cli
from almasi._libraries                   import _Libraries
from almasi.cli.root.commands.library import Library
from almasi.cli.root.commands         import project as project_commands
from almasi.cli.root.commands         import platform as platform_commands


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

	# Both startup commands share canonical application activation and lifetime.
	# ----------------------------------------------------------------------
	def test_start(self):
		for name, arguments, expected in (
			('project', ['alice.demo', 'http://localhost', '127.0.0.1', '8080'],
				{'name': 'alice.demo', 'url': 'http://localhost', 'host': '127.0.0.1', 'port': 8080}),
			('platform', [], {})
		):
			worker = Mock()
			worker.run.side_effect = (Mock(), Mock())
			application = Mock()
			library = Mock()
			library.extend.return_value = application
			core = Mock()
			core.Thread.return_value = worker
			core.Future.return_value.get_result.side_effect = KeyboardInterrupt
			libraries = SimpleNamespace(a=core, **{name: library})
			with (
				patch.object(cli, 'almasi', libraries),
				patch('signal.signal'),
				redirect_stdout(io.StringIO()) as output
			):
				cli.Cli()._dispatch([name, 'start', *arguments])
			library.extend.assert_called_once_with('cli')
			worker.start.assert_called_once()
			assert worker.run.call_args_list[0].kwargs == expected
			assert worker.run.call_args_list[1].args == (application.stop,)
			worker.stop.assert_called_once()
			assert output.getvalue().splitlines() == (['ALMASI_PROJECT_READY'] if name == 'project' else [])

		with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
			cli.Cli()._dispatch(['platform', 'start', 'alice.demo'])

		assert error.exception.code == 2

	# Delegate the explicit listener configuration and image preparation to their owners.
	# ----------------------------------------------------------------------
	def test_start_commands(self):
		project = SimpleNamespace(start=AsyncMock())
		constants = SimpleNamespace(PROJECT_NAME='platform', RUNTIME_IMAGE='almasi-project:local')
		service = SimpleNamespace(rebuild_image=AsyncMock())
		platform = SimpleNamespace(Constants=constants, services=SimpleNamespace(Platform=service), start=AsyncMock())
		core = SimpleNamespace(run_in_thread=AsyncMock())
		libraries = SimpleNamespace(project=project, platform=platform, a=core)

		with patch.object(project_commands, 'almasi', libraries):
			asyncio.run(project_commands.Project().start('alice.demo', 'http://localhost', '0.0.0.0', 80))
			project.start.assert_awaited_once_with('alice.demo', 'http://localhost', '0.0.0.0', 80)

		with patch.object(platform_commands, 'almasi', libraries):
			core.run_in_thread.return_value = b'image'
			asyncio.run(platform_commands.Platform().start())
			service.rebuild_image.assert_not_awaited()
			platform.start.assert_awaited_once_with('platform')
			core.run_in_thread.return_value = b''
			asyncio.run(platform_commands.Platform().start())
			service.rebuild_image.assert_awaited_once()
			assert platform.start.await_count == 2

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
		assert 'name [url] [host] [port]' in output.getvalue()

	# Preserve existing non-start command delegation.
	# ----------------------------------------------------------------------
	def test_project_commands(self):
		service = SimpleNamespace(rename=AsyncMock(), delete=AsyncMock(), copy=AsyncMock())
		libraries = SimpleNamespace(project=SimpleNamespace(services=SimpleNamespace(Project=service)))

		with patch.object(project_commands, 'almasi', libraries):
			cli.Cli()._dispatch(['project', 'rename', 'alice.demo', 'alice.next'])
			service.rename.assert_awaited_once_with('alice.demo', 'alice.next')
			for name, new_name in (('alice.demo', 'alice.rose'), ('alice.demo.weather', 'alice.rose.forecast')):
				cli.Cli()._dispatch(['project', 'copy', name, new_name])
			assert [call.args for call in service.copy.await_args_list] == [
				('alice.demo', 'alice.rose'), ('alice.demo.weather', 'alice.rose.forecast')
			]
			cli.Cli()._dispatch(['project', 'delete', 'alice.demo'])
			service.delete.assert_awaited_once_with('alice.demo')

	# Reset is not part of the project lifecycle API.
	# ----------------------------------------------------------------------
	def test_project_reset_is_absent(self):
		with patch.object(_Libraries, 'run') as run, \
			redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
			cli.Cli()._dispatch(['project', 'reset', 'demo'])

		self.assertEqual(error.exception.code, 2)
		run.assert_not_called()
