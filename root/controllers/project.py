# ==============================================================================
# PROJECT
# ==============================================================================
# PURPOSE:
# Expose project commands without owning the Project runtime.
#
# RESPONSIBILITY BOUNDARIES:
# Owns: Local command arguments, repository acquisition and checkout launch.
# Delegates: Repository operations to Git and lifecycle to Project.
# ==============================================================================

import os
import re
import sys

import almasi


class Project:

	_ROOT         = '~/almasi/users'                                               # Root of user-owned workspaces.
	_TEMPLATE     = 'almasi.project.template'                                      # Independent project repository source.
	_NAME_PATTERN = r'([A-Za-z0-9_][A-Za-z0-9_-]*)\.([A-Za-z0-9_][A-Za-z0-9_-]*)'  # Full project identity.
	_APP_PATTERN  = r'(?:\.([A-Za-z][A-Za-z0-9_]*))?'                              # Optional app name suffix.

	# ======================================================================
	# PRIVATE METHODS
	# ======================================================================

	# Require an explicit full project identity.
	# ----------------------------------------------------------------------
	def _get_name(self, name):
		if re.fullmatch(self._NAME_PATTERN, name) is not None:
			result = name
		else:
			raise ValueError('Expected a full user.project name')

		return result

	# Resolve the project directory before any filesystem mutation.
	# ----------------------------------------------------------------------
	def _get_workspace(self, name):
		user, project_name = name.split('.')
		root         = os.path.realpath(os.path.expanduser(self._ROOT))
		workspace    = os.path.join(root, user, 'projects', project_name)
		is_directory = os.path.isdir(workspace) or not os.path.lexists(workspace)
		is_safe      = os.path.realpath(workspace) == workspace and is_directory

		if is_safe:
			result = workspace
		else:
			raise ValueError(f'Unexpected project workspace: {workspace}')

		return result

	# Resolve the Git service and operation-scoped cloud credentials.
	# ----------------------------------------------------------------------
	def _get_git(self, name):
		user = name.split('.')[0]
		root = os.path.realpath(os.path.expanduser(self._ROOT))
		path = os.path.join(root, user, '.secrets', '.env')

		if os.path.realpath(path) == path:
			constants = almasi.project.Constants
			constants.initialize(path)
			owner = constants.ALMASI_CLOUD_OWNER
			token = getattr(constants, 'GH_WORDWIELD_CLOUD_TOKEN', None)

			if token is not None:
				result = almasi.a.services.Git, owner, token
			else:
				raise ValueError(f'Missing GH_WORDWIELD_CLOUD_TOKEN in {path}')
		else:
			raise ValueError(f'Symbolic link in user configuration path: {path}')

		return result

	# ======================================================================
	# PUBLIC METHODS
	# ======================================================================

	# Acquire the concrete project application and replace the CLI process.
	# ----------------------------------------------------------------------
	def start(
		self,
		name : str  # Full user.project name.
	):
		'Create or start a named project.'
		name     = self._get_name(name)
		checkout = os.path.join(self._get_workspace(name), name)

		git, owner, token = self._get_git(name)

		if os.path.realpath(checkout) == checkout:
			if os.path.lexists(checkout):
				if git.get_remote(checkout) == (owner, name):
					caller = almasi.a.Thread()
					caller.start()
					try:
						caller.run(git.pull, checkout, token=token).get_result()
					finally:
						caller.stop()
				else:
					raise ValueError(f'Unexpected checkout: {checkout}')
			else:
				if not git.exists_remote(owner, name, token=token):
					git.create_remote(
						owner,
						name,
						from_owner = almasi.project.Constants.ALMASI_TEMPLATE_OWNER,
						from_name  = self._TEMPLATE,
						token      = token
					)

				git.clone(owner, name, checkout, token=token)

			os.chdir(checkout)
			os.execv(
				sys.executable,
				[sys.executable, os.path.join(checkout, 'project.py'), name]
			)
		else:
			raise ValueError(f'Symbolic link in project checkout: {checkout}')

	# Permanently delete a stopped project through its owning service.
	# ----------------------------------------------------------------------
	def delete(
		self,
		name : str  # Full user.project name.
	):
		'Permanently delete a project. Stop all its processes first.'
		almasi.project.services.Project.delete(self._get_name(name))

	# Rename the exact repository family and preserve its local workspace.
	# ----------------------------------------------------------------------
	def rename(
		self,
		name     : str,  # Existing full user.project name.
		new_name : str   # New full user.project name within the same user.
	):
		'Rename a project. Stop all its processes first.'
		name       = self._get_name(name)
		target     = self._get_name(new_name)
		can_rename = (
			name.split('.')[0] == target.split('.')[0]
			and target.casefold() != name.casefold()
		)

		if can_rename:
			git, owner, token = self._get_git(name)
			workspace    = self._get_workspace(name)
			destination  = self._get_workspace(target)
			remotes      = git.list_remotes(owner, token=token)
			pattern      = re.compile(re.escape(name) + self._APP_PATTERN)
			repositories = {
				repo : target + repo[len(name):]
				for repo in remotes if pattern.fullmatch(repo)
			}

			is_available = not os.path.lexists(destination) and not any(
				repo.casefold() == target.casefold() or repo.casefold().startswith(target.casefold() + '.')
				for repo in remotes
			)

			if is_available:
				has_project = bool(repositories) or os.path.isdir(workspace)

				if has_project:
					checkouts = {}
					for repo in os.listdir(workspace) if os.path.isdir(workspace) else ():
						checkout    = os.path.join(workspace, repo)
						is_checkout = bool(pattern.fullmatch(repo)) or git.is_cloned(checkout)

						if is_checkout:
							is_valid = (
								repo in repositories and os.path.realpath(checkout) == checkout
								and not os.path.lexists(os.path.join(workspace, repositories[repo]))
								and git.get_remote(checkout) == (owner, repo)
							)

							if is_valid:
								checkouts[repo] = checkout
							else:
								raise ValueError(f'Unexpected checkout: {checkout}')

					for repo, renamed in repositories.items():
						git.rename_remote(owner, repo, renamed, token=token)
						if repo in checkouts:
							git.set_remote(checkouts[repo], owner, renamed)
							os.rename(checkouts[repo], os.path.join(workspace, renamed))

					if os.path.isdir(workspace):
						os.rename(workspace, destination)
				else:
					raise LookupError(f'Unknown project: {name}')
			else:
				raise FileExistsError(target)
		else:
			raise ValueError('Expected a different project name within the same user')
