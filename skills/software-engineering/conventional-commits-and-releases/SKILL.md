---
name: conventional-commits-and-releases
description: Write Conventional Commits, pick the next semver bump, generate a changelog from git log with plain git, and cut annotated release tags. Use for "conventional commits", "what version should I release", "generate changelog from git", "git describe", "annotated vs lightweight tag", "release notes".
---

# Conventional Commits and releases

For a developer or small team that wants readable history, correct version bumps and a changelog without extra tooling: only `git` and `grep` are needed.

## Steps

1. Write commits as `type(scope): description`, optional body, optional footers. Per the 1.0.0 spec (conventionalcommits.org): `feat` means MINOR, `fix` means PATCH, and a breaking change means MAJOR whatever the type. Other types (`docs`, `refactor`, `chore`, `test`, `ci`, `perf`, `build`) are common but not mandated and do not bump the version. Scope is an optional noun in parentheses, such as `fix(api):`.
2. Mark breaking changes in either way. Use `!` before the colon (`feat(api)!: drop v1 routes`), or add a footer `BREAKING CHANGE: <what broke>` (the token must be uppercase; `BREAKING-CHANGE:` is a synonym). Either one alone is enough. With `!`, the description should say what broke. Beyond that, the spec treats everything except `BREAKING CHANGE` as case-insensitive.
3. Find the last release. `git describe --tags --abbrev=0 --exclude '*-*'` prints the nearest tag reachable from HEAD and skips pre-releases such as `v1.1.0-rc1`. It fails if there is no tag; then use the whole history.
4. List what changed since then. `git log v1.0.0..HEAD --format='%h %s' --no-merges`. The `A..B` range means commits in B not in A. Substitute the tag from step 3.
5. Decide the bump. Save this as `bump.sh` and run `sh bump.sh`. It prints `major`, `minor`, `patch` or `none`:
   ```sh
   last=$(git describe --tags --abbrev=0 --exclude '*-*' 2>/dev/null)
   range=${last:+$last..}HEAD
   log=$(git log "$range" --format=%B)
   if echo "$log" | grep -qE '^BREAKING[ -]CHANGE: |^[a-z]+(\([a-z0-9._/-]+\))?!: '; then echo major
   elif echo "$log" | grep -qE '^feat(\([a-z0-9._/-]+\))?: '; then echo minor
   elif echo "$log" | grep -qE '^fix(\([a-z0-9._/-]+\))?: '; then echo patch
   else echo none; fi
   ```
   `%B` includes bodies, so footer breaking changes are caught. Before 1.0.0, many projects bump MINOR for breaking changes; follow semver.org item 4 and decide deliberately.
6. Generate the changelog, one section per type. Git's own regex handles the pattern, so `-E` works with scopes and `!`:
   ```sh
   for t in feat fix; do echo "## $t"; git log "$range" --no-merges -E \
     --grep="^$t(\(.*\))?!?:" --format='- %s (%h)'; done
   ```
   Repeated `--grep` flags are ORed, so `--grep='^feat' --grep='^fix'` gives one flat list. Add `--invert-grep` to see commits that are not conventional. Put breaking changes in their own section, using the step 5 patterns with `git log -E --grep=...`.
7. Tag the release with an annotated tag: `git tag -a v1.2.0 -m "v1.2.0"`. Annotated tags are full objects with tagger, date and message (`git cat-file -t v1.2.0` prints `tag`). A lightweight tag (`git tag v1.2.0-rc1`) is only a pointer (`commit`). Use annotated for releases, because `git describe` and `--follow-tags` expect them.
8. Publish: `git push origin v1.2.0`, or `git push --follow-tags` to push commits plus reachable annotated tags (not run here; see git-push docs). Then paste the step 6 output into the release page.
9. Release notes checklist: version and date; breaking changes first with migration steps; features; fixes; upgrade notes (config, schema, deprecations); links to the compare range (`v1.1.0...v1.2.0`); no internal-only `chore` noise.

## Gotchas

- `git describe` ignores lightweight tags unless you pass `--tags`. Without it, a plain `git describe` can fail or pick an older annotated tag. Always use `--tags`.
- Output like `v1.0.0-5-g4a07fad` means 5 commits past `v1.0.0`, at commit `4a07fad`. `git describe --exact-match --tags HEAD` fails unless HEAD is itself tagged, which makes a good CI guard.
- `git interpret-trailers --parse` is unreliable here: a `BREAKING CHANGE:` line (with a space) makes git reject the whole footer block, so neighbouring footers vanish too. Use grep, not trailers, to detect it.
- A `BREAKING CHANGE:` footer must be separated from the body by a blank line, and the `!` must come right before the colon.
- `git tag --sort=-v:refname` sorts by version, but a pre-release such as `v1.1.0-rc1` is listed above the final `v1.1.0` as if newer; `git -c versionsort.suffix=-rc tag --sort=-v:refname` fixes the order. Prefer `--exclude` for finding the last stable release.
- Rewriting history after tagging leaves the tag pointing at the old commit. Never move a pushed tag; cut a new version.
- Squash-merge workflows need the PR title to follow the format, because only that message lands on the branch.

## Verify

In a throwaway repo, commit `feat: a`, tag `git tag -a v1.0.0 -m x`, then commit `fix(core): b` and `feat(api)!: c`. `sh bump.sh` should print `major`, and the step 6 loop should list `c` under feat and `b` under fix. Replace `c` with `docs: c` and the script should print `patch`.

## Related

- Spec: https://www.conventionalcommits.org/en/v1.0.0/ and https://semver.org
