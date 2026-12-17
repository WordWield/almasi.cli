# ==============================================================================
# PLATFORM
# ==============================================================================
# PURPOSE:
# Start the root Platform through the existing Python loader.
#
# RESPONSIBILITY BOUNDARIES:
# Owns: Command selection and safe Python script execution.
# Delegates: Application lifetime to the shared Project entry.
# ==============================================================================

import os

from almasi._libraries import _Libraries


class Platform:

	_ENTRY = 'project_entry.py'  # Existing shared execution entry.

	# ======================================================================
	# PUBLIC METHODS
	# ======================================================================

	# Start the root Platform without selecting a user or Project.
	# ----------------------------------------------------------------------
	def start(self):
		'Start the root Platform in the foreground.'

		os.environ['PYTHONSAFEPATH'] = '1'
		_Libraries.run('platform', [], entry=self._ENTRY)
