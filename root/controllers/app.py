# ==============================================================================
# APP
# ==============================================================================
# PURPOSE:
# Start the application in the caller's checkout through its native entry.
#
# RESPONSIBILITY BOUNDARIES:
# Owns: CLI argument binding for direct application startup.
# Delegates: Application identity, initialization and lifetime to its entry.
# ==============================================================================

import os
import sys

from almasi import a


class App(a.Singleton):

	_ENTRY = 'main.py'  # Canonical application entry in the caller's checkout.

	# ======================================================================
	# PUBLIC METHODS
	# ======================================================================

	# Start the concrete application without adding another process lifetime.
	# ----------------------------------------------------------------------
	def start(
		self,
		name : str,         # Application participant name.
		url  : str = None   # Optional assigned application URL.
	):
		'Start the application in the current checkout.'

		os.execv(sys.executable, [sys.executable, self._ENTRY, name, url or ''])
