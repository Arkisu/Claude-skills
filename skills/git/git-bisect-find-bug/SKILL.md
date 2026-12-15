---
name: git-bisect-find-bug
description: Find the commit that introduced a bug or broke a test or build using git bisect, by hand or automated with `git bisect run`. Use for "which commit broke this", "find the regression", "it worked last week", "bisect", "first bad commit", or a test that started failing.
---

# Find the breaking commit with git bisect

Binary-search history for the first bad commit: about log2(N) checks instead of N.

## Steps

1. Pick a bad and a good commit. Bad is usually `HEAD`; good is a tag, a date (`git rev-list -1 --before="2 weeks ago" HEAD`) or any commit you know worked. Confirm both by running the check on them first, or bisect will blame the wrong commit.
2. Start from a clean tree (`git status` empty; commit or `git stash` first). Bisect checks out old commits, and a dirty file that differs there aborts the checkout.
3. Write a check script that exits 0 when good and 1 to 127 (not 125) when bad. Use the real failing test or build, for example `#!/bin/sh` then `make test` or `npm test`. Keep it outside the repo (such as `/tmp/check.sh`, `chmod +x`) so checkouts do not remove it. Make it check only the bug, not unrelated failures.
4. Run it:
   ```
   git bisect start <bad> <good>
   git bisect run /tmp/check.sh
   ```
   `start` takes bad first, then good. It prints "<sha> is the first bad commit" with its diff, then stays in bisect state.
5. Always finish with `git bisect reset`. It returns you to the branch you started on.
6. Read the culprit with `git show <sha>`, then fix forward or `git revert <sha>`.

## Manual mode (no script)

```
git bisect start
git bisect bad            # current commit is broken
git bisect good <sha>     # known-good commit
```
Git checks out a midpoint. Test it, then run `git bisect good` or `git bisect bad` (applies to the current commit), and repeat until it names the first bad commit.
- `git bisect skip` when a commit cannot be tested (does not build). Git picks a nearby one.
- `git bisect log` prints your answers so far. Save it with `git bisect log > bisect.log`, and `git bisect replay bisect.log` re-applies it after a reset. Edit the file to correct a wrong answer, then replay.
- `git bisect visualize --oneline` lists the commits still in play.

## Script exit codes for `bisect run`

- 0: good.
- 1 to 124, 126, 127: bad.
- 125: cannot test this commit, skip it. Use it when the build itself is broken at that commit.
- 128 or higher (or negative): abort the whole run. A script killed by a signal, or `exit 130`, prints "bisect run failed" and stops, leaving you mid-bisect.

## Narrowing the search

- Only one directory could be at fault: `git bisect start <bad> <good> -- src/`. Commits that do not touch that path are not tested.
- Merge-heavy history: `git bisect start --first-parent <bad> <good>` tests only the mainline merges. Repeat inside the merged branch to find the exact commit.
- Looking for when something got fixed or changed, not broke: `git bisect start --term-old=slow --term-new=fast`, then use `git bisect slow` and `git bisect fast`. `git bisect terms` shows the names.

## Gotchas

- `git bisect reset -q` is an error ("'-q' is not a valid commit") and does not reset. Use plain `git bisect reset`, then check `git status`.
- Too many 125 skips can end with "We cannot bisect more!" and a list of candidate commits instead of one answer. Fix the check so it tests more commits, or inspect the candidates by hand.
- A flaky test gives wrong answers, because bisect trusts every result. Make the script retry or run the test several times and fail only if it always fails.
- If the check needs a build or dependency install, put it in the script. Generated files and `node_modules` are not versioned, so they may be stale at old commits.
- A dirty tree makes `git bisect good` or `bad` fail on checkout ("local changes ... would be overwritten"). Stash, then `git bisect reset` and start over, or continue after cleaning.
- If the first-bad commit looks unrelated (a docs change, say), your good commit was probably not actually good, or the check is flaky. Re-verify the endpoints.
- To keep working in your tree meanwhile, bisect in a separate worktree: `git worktree add ../bisect HEAD`, run the bisect there, then `git worktree remove ../bisect`. Bisect state is per worktree, so the main tree is untouched.

## Verify

After the result, test the culprit and its parent directly:
```
git checkout <sha>~1 && /tmp/check.sh; echo $?   # expect 0
git checkout <sha>   && /tmp/check.sh; echo $?   # expect 1
git switch <your-branch>   # `git switch -` fails here: HEAD was detached
```
If both are not as expected, the answer is wrong (flaky check or wrong endpoints).

## Related

- `git blame` and `git log -S<text> -- <path>` find who changed a line or when a string appeared, with no test needed.
