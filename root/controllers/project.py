# ==============================================================================
# PROJECT
# ==============================================================================
# PURPOSE:
# Expose project commands without owning the Project runtime.
#
# RESPONSIBILITY BOUNDARIES:
# Owns: Local command arguments, project discovery and checkout launch.
# Delegates: Repository operations to Git and lifecycle to Project.
# ==============================================================================

import os
import re
import sys

import almasi


class Project:

	_ROOT         = '~/almasi'  # Local project workspaces.
	_TEMPLATE     = 'almasi.project.template'  # Independent project repository source.
	_NAME_PATTERN = r'[A-Za-z0-9_][A-Za-z0-9_-]*\.[A-Za-z0-9_][A-Za-z0-9_-]*'  # Full project identity.
	_APP_PATTERN  = r'[A-Za-z][A-Za-z0-9_]*'  # One app name component.

	# ======================================================================
	# PRIVATE METHODS
	# ======================================================================

	# Resolve the local user's project name or an explicit full identity.
	# ----------------------------------------------------------------------
	def _get_name(self, name):
		result = name if '.' in name else os.environ['ALMASI_USER'] + '.' + name

		if not re.fullmatch(self._NAME_PATTERN, result):
			raise ValueError('Expected a valid project name')

		return result

	# Resolve the project directory before any filesystem mutation.
	# ----------------------------------------------------------------------
	def _get_workspace(self, name):
		result = os.path.join(os.path.realpath(os.path.expanduser(self._ROOT)), *name.split('.'))

		if os.path.realpath(result) != result:
			raise ValueError(f'Symbolic link in project workspace: {result}')

		return result

	# ======================================================================
	# PUBLIC METHODS
	# ======================================================================

	# Acquire the concrete project application and replace the CLI process.
	# ----------------------------------------------------------------------
	def start(
		self,
		name: str  # Project name, optionally qualified by user.
	):
		'Create or start a named project.'
		name      = self._get_name(name)
		workspace = self._get_workspace(name)
		checkout  = os.path.join(workspace, name)
		git       = almasi.a.services.Git
		owner     = os.environ['ALMASI_CLOUD_OWNER']
		token     = os.environ['GH_WORDWIELD_CLOUD_TOKEN']

		if os.path.realpath(checkout) == checkout:
			if os.path.lexists(checkout):
				if git.is_cloned(checkout) and git.get_remote(checkout) == (owner, name):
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
					git.create_remote(owner, name, from_owner=os.environ['ALMASI_TEMPLATE_OWNER'],
						from_name=self._TEMPLATE, token=token)

				os.makedirs(workspace, exist_ok=True)
				git.clone(owner, name, checkout, token=token)

			os.chdir(checkout)
			os.execv(sys.executable, [sys.executable, os.path.join(checkout, 'project.py'), name])
		else:
			raise ValueError(f'Symbolic link in project checkout: {checkout}')


	# Display GitHub's project and app inventory without local acquisition.
	# ----------------------------------------------------------------------
	def list(self):
		'List projects and their apps with GitHub descriptions.'
		user    = os.environ['ALMASI_USER']
		git     = almasi.a.services.Git
		remotes = git.list_remotes(os.environ['ALMASI_CLOUD_OWNER'], token=os.environ['GH_WORDWIELD_CLOUD_TOKEN'])
		projects = {}

		for repo, description in sorted(remotes.items()):
			parts = repo.split('.')
			if parts[0] == user and len(parts) in (2, 3) and re.fullmatch(self._NAME_PATTERN, '.'.join(parts[:2])):
				if len(parts) == 2:
					projects.setdefault(parts[1], {})
				elif re.fullmatch(self._APP_PATTERN, parts[2]):
					projects.setdefault(parts[1], {})[parts[2]] = description

		for name, apps in sorted(projects.items()):
			print(f'Project "{name}"')
			for app, description in apps.items():
				description = description or ''
				print(f'- {app} – {description}')
			print()

	# Permanently delete a stopped project through its owning service.
	# ----------------------------------------------------------------------
	def delete(
		self,
		name: str  # Project name, optionally qualified by user.
	):
		'Permanently delete a project. Stop all its processes first.'
		almasi.project.services.Project.delete(self._get_name(name))

	# Rename the exact repository family and preserve its local workspace.
	# ----------------------------------------------------------------------
	def rename(
		self,
		name    : str,  # Existing project name.
		new_name: str   # New project name within the same user.
	):
		'Rename a project. Stop all its processes first.'
		name   = self._get_name(name)
		target = name.split('.')[0] + '.' + new_name

		if re.fullmatch(self._NAME_PATTERN, target) and target != name:
			workspace   = self._get_workspace(name)
			destination = self._get_workspace(target)
			git         = almasi.a.services.Git
			owner       = os.environ['ALMASI_CLOUD_OWNER']
			token       = os.environ['GH_WORDWIELD_CLOUD_TOKEN']
			remotes     = git.list_remotes(owner, token=token)
			repositories = {repo: target + repo[len(name):] for repo in remotes if
				re.fullmatch(re.escape(name) + rf'(?:\.{self._APP_PATTERN})?', repo)}

			if not os.path.lexists(destination) and not any(repo.casefold() == target.casefold() or
				repo.casefold().startswith(target.casefold() + '.') for repo in remotes):
				if (repositories or os.path.isdir(workspace)) and (os.path.isdir(workspace) or not os.path.lexists(workspace)):
					if os.path.isdir(workspace):
						for repo in os.listdir(workspace):
							checkout = os.path.join(workspace, repo)
							if repo in repositories or git.is_cloned(checkout) or re.fullmatch(re.escape(name) + rf'(?:\.{self._APP_PATTERN})?', repo):
								if repo not in repositories or os.path.realpath(checkout) != checkout or not git.is_cloned(checkout) or git.get_remote(checkout) != (owner, repo) or os.path.lexists(os.path.join(workspace, repositories[repo])):
									raise ValueError(f'Unexpected checkout: {checkout}')


					for repo, renamed in repositories.items():
						git.rename_remote(owner, repo, renamed, token=token)
						checkout = os.path.join(workspace, repo)
						if os.path.isdir(checkout):
							git.set_remote(checkout, owner, renamed)
							os.rename(checkout, os.path.join(workspace, renamed))

					if os.path.isdir(workspace):
						os.rename(workspace, destination)
				else:
					raise LookupError(f'Unknown project: {name}')
			else:
				raise FileExistsError(target)
		else:
			raise ValueError('Expected a different project name within the same user')
