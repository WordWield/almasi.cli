# ==============================================================================
# PROJECT
# ==============================================================================
# PURPOSE:
# Expose project commands without owning the Project runtime.
#
# RESPONSIBILITY BOUNDARIES:
# Owns: Project command arguments.
# Delegates: Workspace, configuration and repository operations to Project.
# ==============================================================================

import asyncio

import almasi


class Project:

	# ======================================================================
	# PUBLIC METHODS
	# ======================================================================

	# Start the selected Project with explicit publication and listener settings.
	# ----------------------------------------------------------------------
	async def start(
		self,
		name : str,        # Full user.project identity.
		url  : str = None, # Optional public HTTP(S) URL.
		host : str = None, # Optional listener host.
		port : int = None  # Optional listener port.
	):
		'''Start a named project in the foreground. Omit the URL to use
		configured publication. Host and port configure the listener independently.'''

		await almasi.project.start(name, url, host, port)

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
