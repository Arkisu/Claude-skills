---
name: shell-script-safety
description: Write bash/sh scripts that fail loudly and run safely unattended: set -euo pipefail and where it silently does nothing, quoting, rm -rf guards, mktemp plus trap cleanup, [[ vs [, safe line reading, find -print0, macOS bash 3.2 vs GNU portability, shellcheck SC2086/SC2155/SC2164. Use for "script keeps going after error", "review my bash", "works on Linux not Mac".
---

# Shell script safety

For developers writing bash or POSIX sh that runs unattended (cron, CI, installers) and must stop on error, never delete the wrong thing, and behave the same on macOS and Linux.

All outputs below were produced on macOS with `/bin/bash` 3.2.57 and `/bin/sh`. `shellcheck` is not installed here, so its rules come from the shellcheck wiki, not from runs.

## Steps

1. Start every script with a header, then treat it as a floor, not a guarantee:
   ```bash
   #!/usr/bin/env bash
   set -euo pipefail
   ```
   `-e` exits on failure, `-u` makes an unset variable an error (`unbound variable`, exit 1), `pipefail` makes a pipeline fail if any stage fails. Without pipefail, `false | cat; echo survived` prints `survived`; with it the script exits 1.
2. Handle the places `set -e` does not fire (all confirmed here):
   - Inside a function called from `if`/`while`/`&&`/`||`, errexit is off for the whole function. `f() { false; echo continued; }; if f; then ...` prints `continued`. Check the commands that matter explicitly: `step1 || return 1`.
   - A failing left side of `&&` is not fatal: `false && echo no; echo survived` survives. The last `&&` in a function is fatal, because it becomes the function's status.
   - `cmd || true` swallows the failure on purpose. Use it only where failure is expected (`grep -q x file || true`), never to silence a command you need.
   - `local x=$(false)` and `export Y=$(false)` both succeed (rc 0) because `local`/`export` report their own status. Split them: `local x; x=$(cmd)` then exits 1.
   - Output inside `$(...)` differs by shell mode: `echo "got: $(false; echo hi)"` prints `got: hi` in bash but `got: ` in `/bin/sh` (posix mode keeps errexit inside substitutions). Do not rely on either; keep substitutions to one command.
3. Quote every expansion: `"$var"`, `"$@"`, `"${arr[@]}"`. Unquoted `$f` with `f="a b.txt"` loops twice (`[a]`, `[b.txt]`) and `g='*'; echo $g` expands to the directory listing. This is shellcheck SC2086.
4. Guard destructive paths. `rm -rf "$dir"/*` with `dir` empty becomes `rm -rf /*`. Use `${dir:?}` so bash aborts instead:
   ```bash
   rm -rf "${dir:?dir is empty}"/*
   ```
   Output when empty: `dir: dir is empty`, and the script stops (non-zero: a script file exits 1 under both bash 3.2 and sh; `bash -c`/`sh -c` gives 127). Prefer `rm -rf -- "${dir:?}"` on the directory itself when you can. Also `cd "$d" || exit 1` (SC2164): a failed `cd` otherwise leaves you running in the wrong directory (`still running in <previous dir>`).
5. Make temp dirs and clean up on every exit path:
   ```bash
   tmp=$(mktemp -d "${TMPDIR:-/tmp}/myjob.XXXXXX")
   cleanup() { rm -rf "$tmp"; }
   trap cleanup EXIT
   trap 'exit 130' INT; trap 'exit 143' TERM
   ```
   The EXIT trap ran after a `set -e` failure (exit 1, dir gone). Without the trap the dir leaked. A signal needs its own `trap ... exit N` so EXIT fires; the TERM test printed `cleanup`, rc 143. Always pass an explicit template: bare `mktemp -d` works on macOS and GNU, but `-t` means different things.
6. Use `[[ ]]` in bash scripts and `[ ]` (quoted) in `#!/bin/sh` scripts. `e=; [ $e = x ]` fails with `unary operator expected` (rc 2); `[[ $e = x ]]` returns 1 cleanly; `[ "$e" = x ]` also works. In bash 3.2 a quoted regex on the right of `=~` is literal text and did not match `^a.c$`; put the pattern in a variable (`p='^a.c$'; [[ abc =~ $p ]]`).
7. Read lines with `while IFS= read -r line; do ...; done < file`. Bare `read` strips leading space and eats backslashes (`  lead\tab  ` became `leadtab`). A last line with no trailing newline is dropped; add `|| [ -n "$line" ]` to the condition to keep it.
8. Pass file lists NUL-delimited: `find . -type f -name '*.txt' -print0 | xargs -0 -n1 cmd`. Plain `find | xargs` split `./a b.txt` into `./a` and `b.txt`, and a filename with a newline into two. `-print0` and `xargs -0` both exist in BSD and GNU. `find -exec cmd {} +` needs no xargs at all.
9. Use arrays for argument lists: `args=(--name "a b" --flag); cmd "${args[@]}"` keeps `a b` as one argument. In bash 3.2 with `-u`, expanding an empty array is an error (`a[@]: unbound variable`); use `${a[@]+"${a[@]}"}`.
10. Run `shellcheck script.sh` before shipping (not run here). Key codes, per the shellcheck wiki: SC2086 "Double quote to prevent globbing and word splitting" (fix: `"$1"`, `"$@"`); SC2155 "Declare and assign separately to avoid masking return values" (`local foo; foo=$(mycmd)`; same for `export`/`readonly`); SC2164 "Use `cd ... || exit` in case `cd` fails" (use `|| return` inside functions). Pages: `https://www.shellcheck.net/wiki/SC2086` (and SC2155, SC2164).

## Gotchas

- macOS `/bin/sh` is bash in posix mode: it ran arrays and `[[ ]]` without complaint. A script that passes there can still break under dash on Debian/Ubuntu. Test `#!/bin/sh` scripts with `dash` or `shellcheck -s sh` (neither installed here).
- `/bin/bash` on macOS is 3.2 (2007). Failed here: `mapfile` (command not found), `declare -A` (invalid option), `${s,,}` (bad substitution). Use `while read` loops, parallel arrays or `tr '[:upper:]' '[:lower:]'`, or require bash 4+ and say so.
- In this bash 3.2, `((i++))` with `i=0` and a false `((i==5))` did NOT trigger `set -e` (also under `/bin/sh`). In bash 4.1+ a failing `((...))` (value 0) does exit under `set -e`, while 3.2 does not (https://lists.gnu.org/archive/html/bug-bash/2011-08/msg00101.html, https://alexwlchan.net/til/2024/errexit-and-arithmetic-expressions), so write `i=$((i+1))` and test conditions with `if`.
- BSD vs GNU tools: `sed -i 's/x/y/' f` fails on macOS (`sed: 1: "f.txt...`); `sed -i '' ...` works on BSD only. `sed -i.bak ...` works on both; delete the `.bak`. `date -d` and `stat -c` give `illegal option` on macOS, and `cp --version` too. `readlink -f` worked on this macOS but not older ones. `xargs` with empty input ran nothing here, while GNU runs the command once unless you pass `-r`.
- `yes | head -1` under pipefail exits 141 (SIGPIPE) although nothing is wrong. Avoid `producer | head` in strict scripts, or accept 141 explicitly.
- `kill -9` cannot be trapped, so an EXIT trap will not run for it.

## Verify

Run each fixed snippet under both shells and compare to the outputs above:
```bash
for sh in /bin/bash /bin/sh; do $sh -c 'set -eu; set -o pipefail; false | cat; echo survived'; echo "$sh rc=$?"; done
```
Expect no `survived` and rc 1 for both. For a whole script: `bash -n script.sh` (syntax only), `shellcheck script.sh` if installed, and a dry run with `bash -x script.sh` in a throwaway directory with an empty `dir` variable to prove the `${dir:?}` guard fires.

## Sources

- GNU bash manual: https://www.gnu.org/software/bash/manual/bash.html
- POSIX shell spec: https://pubs.opengroup.org/onlinepubs/9699919799/utilities/V3_chap02.html
- shellcheck wiki: https://www.shellcheck.net/wiki/SC2086, https://www.shellcheck.net/wiki/SC2155, https://www.shellcheck.net/wiki/SC2164
