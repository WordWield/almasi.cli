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

	_ROOT         = '~/almasi/projects'  # Local project workspaces.
	_TEMPLATE     = 'almasi.project.template'  # Independent project repository source.
	_NAME_PATTERN = r'([A-Za-z0-9_][A-Za-z0-9_-]*)\.([A-Za-z0-9_][A-Za-z0-9_-]*)'  # Full project identity.
	_APP_PATTERN  = r'(?:\.([A-Za-z][A-Za-z0-9_]*))?'  # Optional app name suffix.

	# ======================================================================
	# PRIVATE METHODS
	# ======================================================================

	# Resolve the local user's project name or an explicit full identity.
	# ----------------------------------------------------------------------
	def _get_name(self, name):
		result = name if '.' in name else os.environ['ALMASI_USER'] + '.' + name

		if re.fullmatch(self._NAME_PATTERN, result) is not None:
			return result
		else:
			raise ValueError('Expected a valid project name')

	# Resolve the project directory before any filesystem mutation.
	# ----------------------------------------------------------------------
	def _get_workspace(self, name):
		result = os.path.join(os.path.realpath(os.path.expanduser(self._ROOT)), *name.split('.'))

		if os.path.realpath(result) == result and (os.path.isdir(result) or not os.path.lexists(result)):
			return result
		else:
			raise ValueError(f'Unexpected project workspace: {result}')

	# Resolve the Git service and operation-scoped cloud credentials.
	# ----------------------------------------------------------------------
	def _get_git(self):
		return almasi.a.services.Git, os.environ['ALMASI_CLOUD_OWNER'], os.environ['GH_WORDWIELD_CLOUD_TOKEN']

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
		git, owner, token = self._get_git()
		name     = self._get_name(name)
		checkout = os.path.join(self._get_workspace(name), name)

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
					git.create_remote(owner, name, from_owner=os.environ['ALMASI_TEMPLATE_OWNER'],
						from_name=self._TEMPLATE, token=token)

				git.clone(owner, name, checkout, token=token)

			os.chdir(checkout)
			os.execv(sys.executable, [sys.executable, os.path.join(checkout, 'project.py'), name])
		else:
			raise ValueError(f'Symbolic link in project checkout: {checkout}')

	# Display GitHub's project and app inventory without local acquisition.
	# ----------------------------------------------------------------------
	def list(self):
		'List projects and their apps with GitHub descriptions.'
		git, owner, token = self._get_git()
		user     = os.environ['ALMASI_USER']
		pattern  = re.compile(self._NAME_PATTERN + self._APP_PATTERN)
		projects = {}

		for repo, description in sorted(git.list_remotes(owner, token=token).items()):
			if (match := pattern.fullmatch(repo)) and match[1] == user:
				name, app = match.group(2, 3)
				apps      = projects.setdefault(name, [])
				if app is not None:
					description = description or ''
					apps.append(f'- {app} – {description}')

		for name, apps in sorted(projects.items()):
			print('\n'.join([f'Project "{name}"', *apps]), end='\n\n')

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
		target = self._get_name(name.split('.')[0] + '.' + new_name)

		if target != name:
			git, owner, token = self._get_git()
			workspace    = self._get_workspace(name)
			destination  = self._get_workspace(target)
			remotes      = git.list_remotes(owner, token=token)
			pattern      = re.compile(re.escape(name) + self._APP_PATTERN)
			repositories = {repo: target + repo[len(name):] for repo in remotes if pattern.fullmatch(repo)}

			if not os.path.lexists(destination) and not any(repo.casefold() == target.casefold() or
				repo.casefold().startswith(target.casefold() + '.') for repo in remotes):
				if repositories or os.path.isdir(workspace):
					checkouts = {}
					for repo in os.listdir(workspace) if os.path.isdir(workspace) else ():
						checkout = os.path.join(workspace, repo)
						if pattern.fullmatch(repo) or git.is_cloned(checkout):
							if (repo in repositories and os.path.realpath(checkout) == checkout
								and not os.path.lexists(os.path.join(workspace, repositories[repo]))
								and git.get_remote(checkout) == (owner, repo)):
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
