# ==============================================================================
# CLI
# ==============================================================================
# PURPOSE:
# Interpret controller commands directly from public method signatures.
#
# RESPONSIBILITY BOUNDARIES:
# Owns: Command selection, argument binding and terminal failure reporting.
# Delegates: Command behavior to the selected controller.
# ==============================================================================

import argparse
import asyncio
import inspect
import logging
import os
import signal
import stat
import sys
import tempfile
import traceback
from contextlib import suppress
from functools import partial

import almasi
from almasi import a, cli


class Cli:

	_READY_VARIABLE = 'ALMASI_READY_FIFO'  # Native readiness resource supplied by the runtime.
	_APPLICATIONS = ('project', 'platform')  # Commands selecting an inherited application namespace.
	# ======================================================================
	# PRIVATE METHODS
	# ======================================================================

	# Discover declared command controllers through the native library namespace.
	# ----------------------------------------------------------------------
	def _get_controllers(self):
		return dict(cli.controllers.view_modules(a.Singleton).items())

	# Derive command parameters and help from the actual bound methods.
	# ----------------------------------------------------------------------
	def _get_parser(self, controllers):
		parser      = argparse.ArgumentParser(prog='almasi')
		subparsers  = parser.add_subparsers(dest='_controller', required=True)

		for controller_name, controller in controllers.items():
			subparser = subparsers.add_parser(controller_name)
			commands  = subparser.add_subparsers(dest='_command', required=True)

			for method in controller.__list_methods__():
				if method.__name__ in vars(type(controller)):
					command     = commands.add_parser(method.__name__, help=method.__doc__, description=method.__doc__)
					method_args = controller.__get_method_signature__(method.__name__)['inputs']

					for name, field in method_args.items():
						if field.get('type') == list[str]:
							command.add_argument(name, nargs=argparse.REMAINDER)
						else:
							command.add_argument(name, **field, **({'nargs': '?'} if 'default' in field else {}))

		return parser

	# Retain a returned execution through completion and cancel it on interruption.
	# ----------------------------------------------------------------------
	async def _execute(self, method, values, readiness, application):
		result = method(**values)

		if inspect.isawaitable(result) and not isinstance(result, a.Future):
			try:
				result = await result
			except asyncio.CancelledError:
				if application is not None:
					await application.stop()
				raise

		if isinstance(result, a.Future):
			descriptor = None
			try:
				if readiness is not None:
					with suppress(FileExistsError):
						os.mkfifo(readiness, 0o600)
					if stat.S_ISFIFO(os.lstat(readiness).st_mode) and not result.is_done():
						descriptor = os.open(readiness, os.O_RDWR | os.O_NOFOLLOW)
					else:
						raise RuntimeError('Application readiness cannot be published')
				await result
			finally:
				if descriptor is not None:
					os.close(descriptor)
				await result.acancel()

				if result.status == a.Future.FAILED:
					result.get_result()

	# ======================================================================
	# PUBLIC METHODS
	# ======================================================================

	# Bind the selected controller method without interpreting its arguments.
	# ----------------------------------------------------------------------
	def dispatch(
		self,
		arguments: list[str]  # Command coordinates and positional arguments.
	):
		controllers     = self._get_controllers()
		parser          = self._get_parser(controllers)
		values          = vars(parser.parse_args(arguments))
		method_name     = values.pop('_command')
		controller_name = values.pop('_controller')
		method          = controllers[controller_name].__get_method__(method_name)

		# Preserve application identity for both Project lifecycle commands.
		application = None
		if controller_name in self._APPLICATIONS and method_name in ('start', 'stop'):
			application = getattr(almasi, controller_name)
			application.extend('cli')

		readiness = os.environ.get(self._READY_VARIABLE) if (
			application is not None and method_name == 'start'
		) else None

		previous = signal.signal(signal.SIGTERM, signal.default_int_handler)
		thread   = a.Thread()

		try:
			lifetime_future = thread.start(partial(self._execute, method, values, readiness,
				application if method_name == 'start' else None))

			try:
				lifetime_future.get_result()
			except KeyboardInterrupt:
				lifetime_future.cancel()
			finally:
				thread.stop()
		finally:
			signal.signal(signal.SIGTERM, previous)


if __name__ == '__main__':
	try:
		Cli().dispatch(sys.argv[1:])
	except Exception as error:
		reason = traceback.TracebackException.from_exception(error)

		while cause := reason.__cause__ or (None if reason.__suppress_context__ else reason.__context__):
			reason = cause

		print('Error:', str(reason) or reason.exc_type.__name__, file=sys.stderr)

		try:
			directory = a.Directory(cli, tempfile.mkdtemp(prefix='almasi-cli-'), 'cli.error')

			with a.Logger().logging(directory):
				logging.exception('Command failed')

			path = directory.join('log.txt')

			if os.path.getsize(path):
				print('Details:', path, file=sys.stderr)
			else:
				traceback.print_exception(error)
		except Exception:
			traceback.print_exception(error)

		sys.exit(1)
else:
	cli = a.extend('cli')
