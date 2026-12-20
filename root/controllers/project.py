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

from almasi import a, project


class Project(a.Module):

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

		return await project.start(name, url, host, port)
