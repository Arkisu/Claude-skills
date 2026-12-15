---
name: leaked-secret-response
description: Respond to an API key, token or password committed or pushed to git. Revoke and rotate, assess exposure, find every copy in history, rewrite history, prevent a repeat. Use for "I committed my API key", "pushed a secret to GitHub", "remove password from git history".
---

# Leaked secret response

For a developer who just committed or pushed a credential and needs to contain it. The order matters: rotate first, clean history last.

## Steps

1. **Revoke and rotate now.** Create a new credential, deploy it, then revoke the old one in the provider console. Anything that was ever pushed or visible must be treated as stolen, because bots scrape public pushes within minutes and a history rewrite cannot recall copies. Do this before anything else, even before reading further.

2. **Assess exposure.** Was it only committed locally (never pushed)? Then rotating plus a local rewrite is enough. If pushed: is the repo public, or private with many collaborators, forks, CI logs or mirrors? Open the provider's access/audit logs (CloudTrail, GitHub security log, Stripe logs, etc.) and look for use of the old key from unknown IPs between the push time and the revoke time. Report any hits as a security incident.

3. **Find every occurrence.** One commit is rarely the only one, and the value may live in other branches, tags or deleted files.
   ```sh
   git log -S'THE_SECRET_VALUE' --oneline --all      # commits that add or remove the string
   git grep -n 'THE_SECRET_VALUE' $(git rev-list --all)  # file and line in every commit
   git log -p --all | grep -c 'THE_SECRET_VALUE'     # total hits; target is 0
   ```
   `git grep` over a long history can hit the argument-length limit; use `git rev-list --all | xargs -n50 git grep -n 'VALUE'` instead. Also search the current tree, CI config, docs and screenshots.

4. **Rewrite history (only after step 1).** Everyone with a clone must re-clone afterwards, so tell collaborators first and merge or close open PRs.
   - Preferred: `git filter-repo` (separate install, e.g. `brew install git-filter-repo`; not run here). Put `AKIA...==>***REMOVED***` in a file and run `git filter-repo --replace-text that-file` in a fresh clone (not run here). It removes the `origin` remote on purpose; re-add it before pushing.
   - Fallback when it is not installed: `git filter-branch`, which is slow and deprecated but ships with git. `sed "s/SECRET/X/"` breaks on secrets containing `/`, `&` or `+`, so read the secret from an env var in a tiny script (save outside the repo, e.g. `~/redact.py`; the filter runs in a temp dir, so use an absolute path):
     ```python
     import os, sys
     secret = os.environ["LEAKED"]
     for p in sys.argv[1:]:
         if os.path.isfile(p):
             t = open(p, encoding="utf-8", errors="surrogateescape").read()
             if secret in t:
                 open(p, "w", encoding="utf-8", errors="surrogateescape").write(t.replace(secret, "REMOVED"))
     ```
     ```sh
     LEAKED='the/secret+value&' FILTER_BRANCH_SQUELCH_WARNING=1 git filter-branch -f --tree-filter \
       'python3 /abs/path/redact.py config.env app.env' -- --all
     ```
     It only touches the files you list; add every path from step 3, or the secret survives in the others. Tested here with `ab/cd+ef&gh==` in `config.env`, `app.env` and an unlisted `other.txt`: the two listed files became `REMOVED`, `other.txt` kept the secret. To delete a file instead, use `--index-filter 'git rm --cached --ignore-unmatch config.env'` (not run here). Quote the value so your shell does not expand `&`, and clear it from shell history.
   - Filter-branch keeps the old commits under `refs/original/`, and the reflog keeps them too. Purge both:
     ```sh
     git for-each-ref --format='%(refname)' refs/original | xargs -n1 git update-ref -d
     git reflog expire --expire=now --all && git gc -q --prune=now
     ```
   - Publish: `git push --force --all` and `git push --force --tags` (not run here). Use `--force-with-lease` per branch if you prefer a safety check.
   - Platform side (from GitHub's "Removing sensitive data from a repository" docs, not run here): force-pushing does not clear GitHub's cached views or `refs/pull/*` PR refs, and forks keep the old commits. Ask GitHub Support to purge cached views and PR refs, ask fork owners to delete forks, and tell collaborators to re-clone rather than merge. Support only helps when rotation cannot mitigate the risk, which is another reason step 1 comes first.

5. **Prevent recurrence.**
   - Put secret files in `.gitignore` (`.env`, `*.pem`, `*.key`) before creating them, and commit an `.env.example` with fake values. Check with `git check-ignore -v .env`.
   - Read secrets from environment variables or a secret manager, never from source.
   - Add a pre-commit scan. Minimal hook, saved as `.git/hooks/pre-commit` and made executable (local only, not shared by clones; use a tool such as gitleaks or the `pre-commit` framework for teams, not run here):
     ```sh
     #!/bin/sh
     if git diff --cached -U0 | grep -E '^\+.*(AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{36}|-----BEGIN [A-Z ]*PRIVATE KEY)'; then
       echo "pre-commit: possible secret staged, commit blocked" >&2; exit 1
     fi
     ```
   - On GitHub, enable secret scanning and push protection in the repo's Code security settings (not run here).

## Gotchas

- Deleting the file in a new commit removes nothing; the key stays in earlier commits (the demo's `git log -S` still found it after a `git rm` commit).
- After `filter-branch`, `git log -p --all` still showed the secret because of `refs/original/`; it only reached zero after deleting those refs, expiring the reflog and running gc.
- Rewritten commits get new hashes; open PRs, tags and branch protections need attention.
- Rewriting does not fix leaks in CI logs, issue comments, chat, or packages you published.
- The pre-commit regex only knows a few formats; it misses generic passwords.

## Verify

In a throwaway repo, commit `KEY=AKIAFAKEFAKEFAKE0000`, delete it in a later commit, run the step 3 and 4 commands, then:
```sh
git log -p --all | grep -c AKIAFAKE      # expect 0
git log -S'AKIAFAKEFAKEFAKE0000' --all --oneline   # expect no output
```
Also confirm the old credential returns an auth error from the provider, and that a staged fake key makes the pre-commit hook exit 1.

## Related

- GitHub docs: "Removing sensitive data from a repository".
