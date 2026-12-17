# ==============================================================================
# PLATFORM
# ==============================================================================
# PURPOSE:
# Configure and start the root Platform.
#
# RESPONSIBILITY BOUNDARIES:
# Owns: Root startup prerequisites and command arguments.
# Delegates: Application lifetime to Platform.
# ==============================================================================

import subprocess

import almasi


class Platform:

	# ======================================================================
	# PUBLIC METHODS
	# ======================================================================

	# Start the root Platform without selecting a user or Project.
	# ----------------------------------------------------------------------
	async def start(self):
		'Start the root Platform in the foreground.'

		platform  = almasi.platform
		constants = platform.Constants
		images    = await almasi.a.run_in_thread(subprocess.check_output, [
			'docker', 'image', 'ls', '--quiet', '--filter', f'reference={constants.RUNTIME_IMAGE}'
		])

		if not images.strip():
			await platform.services.Platform.rebuild_image()

		await platform.start(constants.PROJECT_NAME)
