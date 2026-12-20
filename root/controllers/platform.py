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

from almasi import a, platform


class Platform(a.Module):

	# ======================================================================
	# PUBLIC METHODS
	# ======================================================================

	# Start the root Platform without selecting a user or Project.
	# ----------------------------------------------------------------------
	async def start(self):
		'Start the root Platform in the foreground.'

		return await platform.start(platform.Constants.PROJECT_NAME)
