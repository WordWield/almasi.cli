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


class Platform:

	# ======================================================================
	# PUBLIC METHODS
	# ======================================================================

	# Start the root Platform without selecting a user or Project.
	# ----------------------------------------------------------------------
	async def start(self):
		'Start the root Platform in the foreground.'

		await almasi.platform.start(almasi.platform.Constants.PROJECT_NAME)
