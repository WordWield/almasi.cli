# ==============================================================================
# PROJECT
# ==============================================================================
# PURPOSE:
# Expose project commands without owning the Project runtime.
#
# RESPONSIBILITY BOUNDARIES:
# Owns: Command arguments and replacement of the CLI by the concrete application.
# Delegates: Workspace, configuration and repository operations to Project.
# ==============================================================================

import os
import sys

import almasi


class Project:

	_ENTRY = 'project.py'  # Entry of the prepared concrete project.

	# ======================================================================
	# PUBLIC METHODS
	# ======================================================================

	# Prepare the checkout through its owner and replace the CLI process.
	# ----------------------------------------------------------------------
	def start(
		self,
		name : str  # Full user.project name.
	):
		'Create or start a named project.'

		service = almasi.project.services.Project
		caller  = almasi.a.Thread()
		caller.start()

		try:
			checkout = caller.run(service.prepare, name).get_result()
		finally:
			caller.stop()

		os.chdir(checkout)
		os.execv(
			sys.executable,
			[sys.executable, os.path.join(checkout, self._ENTRY), name]
		)

	# Permanently delete a stopped project through its owning service.
	# ----------------------------------------------------------------------
	def delete(
		self,
		name : str  # Full user.project name.
	):
		'Permanently delete a project. Stop all its processes first.'

		almasi.project.services.Project.delete(name)

	# Rename a stopped project through its owning service.
	# ----------------------------------------------------------------------
	def rename(
		self,
		name     : str,  # Existing full user.project name.
		new_name : str   # New full user.project name within the same user.
	):
		'Rename a project. Stop all its processes first.'

		almasi.project.services.Project.rename(name, new_name)
