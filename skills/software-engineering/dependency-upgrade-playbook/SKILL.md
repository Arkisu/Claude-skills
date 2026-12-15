---
name: dependency-upgrade-playbook
description: Upgrade outdated Python (pip) or Node (npm) dependencies without breaking the app: list what is outdated, read changelogs, upgrade one at a time, keep the lockfile honest, run tests, git-bisect a bad bump, roll back. Use for "update my dependencies", "pip list --outdated", "npm outdated", "which upgrade broke it".
---

# Dependency upgrade playbook

For a developer who needs to bump libraries safely: every upgrade is a small, reversible commit, and a failing test points at one package.

## Steps

1. Start from green. Run the test suite and commit any pending work. If tests fail before you touch anything, you cannot attribute failures later.
2. Record the known-good state in version control: `pip freeze > requirements.lock` (Python), or commit `package.json` and `package-lock.json` (npm). This file is your rollback point.
3. List what is outdated, inside the project's venv or folder:
   - `pip list --outdated` (add `--format=json` for scripts). It also lists pip itself; ignore that row.
   - `npm outdated`. It shows Current, Wanted (highest version your `package.json` range allows) and Latest. It may exit non-zero when something is outdated (not run here), so handle the exit code before using it in CI. `--json` is available.
4. Triage each row by the version jump, then read the changelog before bumping. Look for "Breaking", "Removed", "Deprecated", "Migration" in the GitHub releases page, `CHANGELOG`, or the PyPI/npm project links. Search your code for every API the notes mention. Then run your tests with deprecation warnings as errors on the current version (`python -W error::DeprecationWarning ...`), because a deprecation you can see now is a removal in the next release.
5. Upgrade one package at a time, smallest risk first (patch, then minor, then major). Pin it exactly so the change is visible in the diff:
   - pip: `pip install jinja2==3.1.6`, then `pip freeze > requirements.lock`.
   - npm: `npm install --save-exact is-odd@3.0.1` (writes both files; without `--save-exact` npm writes `^3.0.1`). `npm install pkg@latest` rewrites the range to `^<latest>`.
   Check `pip check` (reports broken dependency requirements) or `npm ls` after each bump.
6. Run the tests, then commit with the old and new version in the message (`bump jinja2 3.0.3 -> 3.1.6`). One package per commit is what makes step 8 work.
7. Group only what must move together: a library plus its companion (a framework and its plugins, a package and its type stubs). Group patch-level bumps of unrelated packages only when your suite is fast and trustworthy. Never mix a major bump into a batch.
8. If something breaks later and you do not know which bump did it, bisect the history of the lockfile. `check.sh` exits 0 good, 1 bad, 125 skip:
   ```
   #!/bin/sh
   cd "$(git rev-parse --show-toplevel)" || exit 125
   pip install -q -r requirements.lock >/dev/null 2>&1 || exit 125
   python -m pytest -q >/dev/null 2>&1
   ```
   Keep the script outside the repo and `chmod +x` it, then `git bisect start <bad> <good>`, `git bisect run /path/to/check.sh`, and `git bisect reset` when done. Git names the first bad commit, which is one package bump. The install step must make the environment match the lockfile exactly, or you are testing a mixed state.
9. Roll back by reverting the commit (`git revert <sha>`) or, for an uncommitted attempt, `git checkout requirements.lock package.json package-lock.json`. Then rebuild the environment from the file: `pip install -r requirements.lock` or `npm ci`.

## Semver: what it means and where it lies

- `MAJOR.MINOR.PATCH`: major may break the API, minor adds features compatibly, patch fixes bugs. It is a promise by the maintainer, not a guarantee.
- Many Python packages do not follow semver (calendar versions, or breaking changes in minors). Treat any bump as risky until tests pass.
- In npm, `^2.0.0` allows `2.x.y` but not 3; `~2.0.0` allows `2.0.y`. For `0.x` versions, `^0.2.3` allows only `0.2.x`. So "wanted" is the safe-by-promise ceiling, "latest" may be a major away.
- Real example from this recipe: Jinja2 went from 3.0.3 to 3.1.6 (a minor), and `from jinja2 import Markup` stopped working, as the 3.0 deprecation warning had said it would. Removals after a deprecation period are routinely shipped in minors.
- Transitive dependencies change under you. `pip install -U jinja2` only upgrades what is needed and leaves MarkupSafe pinned where it was, which is a combination the maintainers may never have tested.

## Gotchas

- `pip list --outdated` reflects the interpreter that runs it. Activate the venv first, or you list your global packages.
- `pip freeze` lists installed packages including transitive ones, but not why they are there. Keep the human-written `requirements.in` (or `pyproject.toml`) with your direct deps and loose ranges next to the frozen lock, so you can tell what you chose from what came along.
- `pip install -r requirements.lock` does not remove packages that are no longer listed (not run here); use a fresh venv to confirm the lock is complete.
- `npm install` may rewrite the lockfile; `npm ci` installs exactly the lock and fails with EUSAGE if `package.json` and `package-lock.json` disagree. Use `npm ci` in CI and when bisecting. Commit the lockfile for apps.
- `npm update` stays inside your ranges, so it never crosses a major; a major needs an explicit `npm install pkg@x`.
- Do not "fix" a failing upgrade by loosening the test. Either adapt your code to the new API in the same commit, or pin the old version with a comment saying why and what unblocks it.
- A green suite only covers what is tested. Run the app once, and exercise paths with no tests (templating, serialization, CLI entry points).
- Security fixes are the exception to one-at-a-time-when-convenient: upgrade those promptly, still in their own commit.

## Verify

After the last bump: create a fresh venv (`python3 -m venv .venv2`) or delete `node_modules`, install only from the lockfile (`pip install -r requirements.lock` or `npm ci`), run `pip check` or `npm ls`, and run the tests. Then `pip list --outdated` / `npm outdated` shows only the packages you chose to hold back, each with a comment saying why.

## Related

- `pip install --dry-run pkg==X` previews what pip would install without changing the environment. `pip index versions pkg` lists available versions.
