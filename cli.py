# ==============================================================================
# CLI
# ==============================================================================
# PURPOSE:
# Interpret controller commands directly from public method signatures.
#
# RESPONSIBILITY BOUNDARIES:
# Owns: Controller and method selection, help and argument binding.
# Delegates: Command behavior to the selected controller.
# ==============================================================================

import argparse
import importlib
import inspect
import pkgutil
import signal
import sys

import almasi


class Cli:

	_APPLICATIONS = ('project', 'platform')  # Commands that own a foreground application lifetime.
	_READY        = 'ALMASI_PROJECT_READY'   # Successful startup record observed by Platform.

	# ======================================================================
	# PRIVATE METHODS
	# ======================================================================

	# Discover controller modules through the entry's Python package.
	# ----------------------------------------------------------------------
	def _get_controllers(self):
		package_name = 'root.commands'
		if __package__:
			package_name = f'{__package__}.{package_name}'

		package     = importlib.import_module(package_name)
		controllers = {}

		for module in pkgutil.iter_modules(package.__path__):
			if not module.ispkg and not module.name.startswith('_'):
				name         = module.name
				class_name   = ''.join(part.capitalize() for part in name.split('_'))
				controller   = importlib.import_module(f'{package_name}.{name}')

				controllers[name] = getattr(controller, class_name)()

		return controllers

	# Derive command parameters and help from the actual bound methods.
	# ----------------------------------------------------------------------
	def _add_methods(self, parser, controller):
		commands = parser.add_subparsers(dest='_command', required=True)

		for name, method in inspect.getmembers(controller, inspect.ismethod):
			if not name.startswith('_'):
				description = inspect.getdoc(method)
				command     = commands.add_parser(name, help=description, description=description)

				for parameter in inspect.signature(method).parameters.values():
					if parameter.annotation == list[str]:
						command.add_argument(parameter.name, nargs=argparse.REMAINDER)
					else:
						options = {'type': parameter.annotation}

						if parameter.default is not inspect.Parameter.empty:
							options.update(nargs='?', default=parameter.default)

						command.add_argument(parameter.name, **options)

	# Bind the selected controller method without interpreting its arguments.
	# ----------------------------------------------------------------------
	def _dispatch(self, arguments: list[str]):
		parser      = argparse.ArgumentParser(prog='almasi')
		commands    = parser.add_subparsers(dest='_controller', required=True)
		controllers = self._get_controllers()

		for name, controller in controllers.items():
			self._add_methods(commands.add_parser(name), controller)

		values  = vars(parser.parse_args(arguments))
		name    = values.pop('_controller')
		command = values.pop('_command')
		method  = getattr(controllers[name], command)

		if name in self._APPLICATIONS and command == 'start':
			application = getattr(almasi, name).extend('cli')
			signal.signal(signal.SIGTERM, signal.default_int_handler)

			caller = almasi.a.Thread()
			caller.start()

			try:
				started = caller.run(method, **values)

				try:
					started.get_result()
					if name == 'project':
						print(self._READY, flush=True)
					almasi.a.Future().get_result()
				except KeyboardInterrupt:
					started.cancel()
				finally:
					caller.run(application.stop).get_result()
			finally:
				caller.stop()
		else:
			method(**values)


if __name__ == '__main__':
	Cli()._dispatch(sys.argv[1:])
