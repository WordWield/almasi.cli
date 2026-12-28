# ==============================================================================
# PROJECT
# ==============================================================================
# PURPOSE:
# Expose project commands without owning the Project runtime.
#
# RESPONSIBILITY BOUNDARIES:
# Owns: Project command arguments.
# Delegates: Project directory, configuration and repository operations to Project.
# ==============================================================================

import almasi
from almasi import a


class Project(a.Singleton):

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

		return await almasi.project.start(name, url, host, port)
