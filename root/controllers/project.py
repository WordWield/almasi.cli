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

import asyncio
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
		name : str,        # Full user.project name.
		port : int = None  # Optional listener port.
	):
		'''Create or start a named project. Omit port or use 0 to select a free
		port automatically; otherwise specify a TCP port from 1 to 65535.'''

		checkout  = asyncio.run(almasi.project.services.Project.prepare(name))
		arguments = [sys.executable, os.path.join(checkout, self._ENTRY), name]

		if port is not None:
			arguments.append(str(port))

		os.chdir(checkout)
		os.execv(sys.executable, arguments)

	# Permanently delete a stopped project through its owning service.
	# ----------------------------------------------------------------------
	def delete(
		self,
		name : str  # Full user.project name.
	):
		'Permanently delete a project. Stop all its processes first.'

		asyncio.run(almasi.project.services.Project.delete(name))

	# Rename a stopped project through its owning service.
	# ----------------------------------------------------------------------
	def rename(
		self,
		name     : str,  # Existing full user.project name.
		new_name : str   # New full user.project name within the same user.
	):
		'Rename a project. Stop all its processes first.'

		asyncio.run(almasi.project.services.Project.rename(name, new_name))

	# Copy published source through the owning service without starting it.
	# ----------------------------------------------------------------------
	def copy(
		self,
		name     : str,  # Full source project or petal identity.
		new_name : str   # Full destination identity of the same kind and user.
	) -> None:
		'Copy a project family or petal into new independent repositories.'

		asyncio.run(almasi.project.services.Project.copy(name, new_name))
