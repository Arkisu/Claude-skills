---
name: linux-permissions-and-sudo
description: Diagnose Linux 'permission denied' and give services least privilege. Covers ls -l/stat, chmod, directory execute bit, chown, umask, setuid/setgid/sticky, namei -l, ACLs, system users, safe sudoers edits, and SELinux/AppArmor. Use for "permission denied", "chmod 777", "service can't read file", "sudoers".
---

# Linux permissions and sudo

Checked against official docs; not run on Linux in this repo's CI. The chmod, umask and `stat` behavior below was run on macOS (BSD userland); Linux-only tools are marked (not run here).

For a developer who hit "permission denied", or who must run a service with the least privilege that works. Find the real blocker before changing modes.

## Steps

1. Read the mode and owner of the target: `ls -l file` and `ls -ld dir`. Format: type, then owner/group/other triplets `rwx`, then owner and group. Whichever class applies to you first (owner, else group, else other) decides; classes do not stack.
2. Get machine-readable output. GNU/Linux: `stat -c '%A %a %U:%G %n' file`. BSD/macOS rejects `-c` ("illegal option"); there use `stat -f '%Sp %Lp %Su:%Sg %N' file`. Scripts meant for both need a branch or `ls -l`.
3. Find which parent blocks you: `namei -l /full/path/to/file` (util-linux; (not run here)). `-l` equals `-m -o -v`, so it prints mode, owner and group of every component. The first component without `x` for your user is the culprit. Reaching a file needs `x` on every parent directory, not just `r` on the file.
4. Fix with the narrowest change. Octal: `chmod 640 file` (r=4, w=2, x=1, digits are owner/group/other). Symbolic: `chmod u+x,g-r,o= file` changes only what you name. Verified on macOS: `chmod u+x,g-r,o=` took 640 to 700.
5. Directories need different bits: `r` lists names, `x` lets you enter or open names inside, `w` (with `x`) creates and deletes entries. `chmod 100 dir` lets you `cat dir/known` but `ls dir` fails; `chmod 000 dir` blocks both (both verified on macOS). Use `chmod -R` with care: it also adds `x` to data files. Prefer `find dir -type d -exec chmod 755 {} +` and `find dir -type f -exec chmod 644 {} +`.
6. Fix ownership, not modes, when the wrong account owns it: `sudo chown svcuser:svcgroup path` (`-R` for a tree). Make a shared group own the dir and set group permissions rather than opening `o+rwx`.
7. Set defaults for new files with `umask`. New files start at 666 and dirs at 777, minus the mask. Verified: `umask 077` gives files 600 and dirs 700; `umask 022` gives 644 and 755. For a systemd service, set the mask in its unit rather than shell profiles (see `UMask=` in systemd.exec; (not run here)).
8. Special bits (first octal digit): 4 setuid, 2 setgid, 1 sticky. `chmod 4755 f` shows `-rwsr-xr-x` (verified). On a Linux directory, setgid makes new files inherit the directory's group (good for shared project dirs), and sticky (`1777`, as in `/tmp`) lets only a file's owner delete it (`t` in `ls -l`, verified). Never setuid shell scripts or editors; Linux ignores setuid on scripts, and on binaries it is an escalation path.
9. Need one extra user without changing the owner or group: use ACLs. `getfacl path`; `setfacl -m u:alice:rw path`; for files created later in a directory `setfacl -d -m u:alice:rw dir`; remove one entry `setfacl -x u:alice path`; remove all `setfacl -b path`; `-R` recurses (all (not run here)). A `+` after the mode in `ls -l` signals an ACL exists. The mask entry caps named-user and group rights, so `getfacl` may show `#effective:` lower than you set.
10. Run a service as its own account: `sudo useradd --system --shell /usr/sbin/nologin --no-create-home svcuser`. `--system` picks a UID from the system range and does not create a home by default; `nologin` blocks interactive login (shell path varies: `/sbin/nologin` on RHEL-family). Then `chown` only its data/state dirs to it, keep code root-owned and read-only, and set `User=svcuser` in the unit (systemd.exec; (not run here)).
11. Grant sudo narrowly. Never edit `/etc/sudoers` with a plain editor. Write a drop-in with `sudo visudo -f /etc/sudoers.d/90-deploy` containing e.g. `deploy ALL=(root) /usr/bin/systemctl restart myapp`. Sudoers files must be mode 0440, root-owned; `visudo` validates syntax on save, and `sudo visudo -c` re-checks the whole config (exit 0 ok, 1 error; with no file path given, visudo also flags wrong owner/mode, per visudo(8)).
12. If modes, owner and ACLs all look right and access is still denied, suspect a mandatory access control layer. SELinux: `getenforce` (Enforcing, Permissive or Disabled), `ls -Z path` for the label, `sudo ausearch -m avc -ts recent` for denials, and `restorecon -nv path` (dry run) then `restorecon -Rv path` to reset labels. AppArmor: `sudo aa-status` (needs root) lists profiles in enforce or complain mode. All (not run here).

## Gotchas

- Do not "fix" denials with `chmod 777` or `chmod -R 777`. It hides the cause and exposes data; run `namei -l` first.
- Copying or moving files with `mv` keeps the source file's SELinux label; `cp` creates a new file using your umask and the destination's default label (per docs, not run here). After moving data into a service dir, recheck owner and, on SELinux hosts, the label.
- sudoers drop-ins with a `.` in the name or ending in `~` are silently skipped, so `90-deploy.conf` is ignored. Files load in lexical order and the last matching rule wins, so a later `NOPASSWD: ALL` overrides your narrow rule.
- `NOPASSWD` removes the password gate; any code running as that user (a compromised app, a dev dependency) gets that command with no prompt. Limit it to exact command paths with fixed arguments, never `ALL`, and never to commands that can spawn a shell (editors, `less`, `find`, `tar`).
- A broken file in `/etc/sudoers.d/` can lock out sudo. Keep a root shell open while editing, or use `visudo -f`, which refuses to save a syntax error.
- Group changes do not apply to an already-running session or service. Re-login, or restart the service, after `usermod -aG`.
- `ls -l` on a symlink shows `lrwxrwxrwx`; its mode is meaningless. The target's mode and every parent of the target matter.

## Verify

- `namei -l path` shows `x` for your user on every directory. Then test as the real account, not as root: `sudo -u svcuser test -r path && echo ok` (or `cat path`).
- `sudo visudo -c` exits 0; `sudo -l -U deploy` lists only the intended commands.
- `ls -l` shows no `o+w` you did not intend; `getenforce` or `aa-status` shows no new denials after the retry.

## Sources

- https://man7.org/linux/man-pages/man1/namei.1.html
- https://man7.org/linux/man-pages/man5/sudoers.5.html
- https://man7.org/linux/man-pages/man8/visudo.8.html
- https://man7.org/linux/man-pages/man1/setfacl.1.html
- https://man7.org/linux/man-pages/man8/useradd.8.html
- https://man7.org/linux/man-pages/man1/ls.1.html
- https://man7.org/linux/man-pages/man8/restorecon.8.html
- https://man7.org/linux/man-pages/man8/ausearch.8.html
- https://manpages.ubuntu.com/manpages/noble/man8/aa-status.8.html
