# ==============================================================================
# PLATFORM
# ==============================================================================
# PURPOSE:
# Start the root Platform.
#
# RESPONSIBILITY BOUNDARIES:
# Owns: Root startup command.
# Delegates: Application lifetime to Platform.
# ==============================================================================

import almasi
from almasi import a


class Platform(a.Singleton):

	# ======================================================================
	# PUBLIC METHODS
	# ======================================================================

	# Start the root Platform without selecting a user or Project.
	# ----------------------------------------------------------------------
	async def start(self):
		'Start the root Platform in the foreground.'

		platform = almasi.platform
		return await platform.start(platform.Constants.PROJECT_NAME)
