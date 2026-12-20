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
import inspect
import signal
import sys

from almasi import a, cli


class Cli:

	# ======================================================================
	# PRIVATE METHODS
	# ======================================================================

	# Discover controller modules through the entry's Python package.
	# ----------------------------------------------------------------------
	def _get_controllers(self):
		modules = cli.controllers.view_modules(a.Module).items()
		return { name: cls() for name, cls in modules }
		
	# Derive command parameters and help from the actual bound methods.
	# ----------------------------------------------------------------------
	def _get_parser(self, controllers):
		parser      = argparse.ArgumentParser(prog='almasi')
		subparsers  = parser.add_subparsers(dest='_controller', required=True)

		for controller_name, controller in controllers.items():
			subparser = subparsers.add_parser(controller_name)
			commands  = subparser.add_subparsers(dest='_command', required=True)

			for method in controller.__list_methods__():
				command     = commands.add_parser(method.__name__, help=method.__doc__, description=method.__doc__)
				method_args = controller.__get_method_signature__(method.__name__)['inputs']

				for name, field in method_args.items():
					if field.get('type') == list[str]:
						command.add_argument(name, nargs=argparse.REMAINDER)
					else:
						command.add_argument(name, **field, **({'nargs': '?'} if 'default' in field else {}))
						
		return parser

	# ======================================================================
	# PUBLIC METHODS
	# ======================================================================

	# Bind the selected controller method without interpreting its arguments.
	# ----------------------------------------------------------------------
	def dispatch(self, arguments: list[str]):
		controllers     = self._get_controllers()
		parser          = self._get_parser(controllers)
		values          = vars(parser.parse_args(arguments))
		method_name     = values.pop('_command')
		controller_name = values.pop('_controller')
		method          = controllers[controller_name].__get_method__(method_name)

		signal.signal(signal.SIGTERM, signal.default_int_handler)

		thread = a.Thread()
		thread.start()

		try:
			future = thread.run(method, **values)

			try:
				future.get_result()
			except KeyboardInterrupt:
				future.cancel()
		finally:
			thread.stop()


if __name__ == '__main__':
	Cli().dispatch(sys.argv[1:])
