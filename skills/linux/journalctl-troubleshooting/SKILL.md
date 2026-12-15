---
name: journalctl-troubleshooting
description: Read systemd logs fast when a Linux service failed or a box misbehaves. Covers journalctl by unit, boot, time window, priority, kernel, follow, JSON output, field matches, disk usage and vacuuming, persistent storage, plus systemctl status/--failed and dmesg -T. Use for "service won't start", "why did it crash", "logs from last boot", "journal too big".
---

# journalctl troubleshooting

Checked against official docs; not run on Linux in this repo's CI.

For anyone whose systemd service failed or whose server misbehaved and who needs the relevant log lines in under a minute.

## Steps

1. Find what is broken: `systemctl --failed` lists units in the failed state. Then `systemctl status UNIT` shows state, exit code, the process tree and the last 10 journal lines of the current or most recent run. Add `-l` to stop long lines being ellipsized, or `-n 50` for more lines.
2. Read the unit's full log: `journalctl -u UNIT --no-pager -n 200`. `-u` can be repeated and accepts patterns. `--no-pager` keeps output pasteable; `-n` limits to the last N lines.
3. Jump to the end in a pager with explanations: `journalctl -xeu UNIT`. `-e` goes to the end (implies `-n 1000` and the current boot), `-x` adds catalog help text. Do not paste `-x` output into bug reports; the docs advise against it.
4. Pick the boot. `journalctl --list-boots` prints boot offsets with first and last timestamps. `-b` is the current boot, `-b -1` the previous one (use this after a crash or reboot). `-b all` removes the filter.
5. Cut by time: `--since "2026-12-15 09:00" --until "10:30"`, or `--since yesterday`, or relative `--since -30min` (also `"30min ago"`). `yesterday` means midnight of the previous day, not 24 hours ago. A missing time of day means 00:00:00.
6. Cut by severity: `-p err` shows err and everything more severe (crit, alert, emerg). `-p warning..err` is an inclusive range. Combine, for example `journalctl -b -1 -p err --no-pager`.
7. Follow live while you reproduce the problem: `journalctl -fu UNIT`. Ctrl-C stops it. Start it before you restart the service so you see the failure.
8. Kernel messages (OOM kills, disk errors, driver faults): `journalctl -k -b -1` for the previous boot (`-k` implies the current boot unless you give `-b`). For the kernel ring buffer directly: `dmesg -T` for readable timestamps, `dmesg -l err,warn` to filter levels, `dmesg -w` to follow.
9. Search and match fields. `--grep 'timeout'` matches the message text (all-lowercase patterns are case-insensitive). Field matches are exact: `journalctl _PID=1234`, `_SYSTEMD_UNIT=nginx.service`, `_COMM=sshd`. Different fields are ANDed, repeated values of one field are ORed, and a lone `+` between groups is OR.
10. Inspect all fields of an entry: `journalctl -u UNIT -n 1 -o json-pretty`. Use `-o cat` for the bare message text, handy in pipes. List the field names to match on from the JSON output.
11. If the journal itself is the problem, check size: `journalctl --disk-usage`. Free space by deleting archived files only: `sudo journalctl --vacuum-size=500M` or `--vacuum-time=2weeks` (also `--vacuum-files=N`). Active files are never removed, so the result can stay above the target; add `--rotate` to archive the active file first.
12. Make logs survive reboots. `Storage=persistent` writes to `/var/log/journal`; `volatile` keeps logs in memory under `/run/log/journal` and loses them at reboot. `auto` is persistent only if `/var/log/journal` already exists. To enable, `sudo mkdir -p /var/log/journal`, or set a drop-in `/etc/systemd/journald.conf.d/60-storage.conf` containing `[Journal]` and `Storage=persistent`. With either option, then run `sudo systemctl restart systemd-journald` (or `journalctl --flush`). Cap growth with `SystemMaxUse=` in the same drop-in.
13. Clear a unit stuck at "failed" or hitting its start limit, after fixing the cause: `sudo systemctl reset-failed UNIT`.

## Gotchas

- `-b -1` returns nothing on volatile storage after a reboot; the previous boot's logs were never kept. `--list-boots` shows only one boot in that case. Fix with step 12.
- Non-root users see only their own entries unless in the `systemd-journal`, `adm` or `wheel` group. "No entries" can mean permissions; use `sudo` or join the group.
- `systemctl status` shows only the latest invocation. Older runs need `journalctl -u`.
- `dmesg -T` timestamps can be wrong after suspend/resume; the man page warns about this. Prefer `journalctl -k`, which stores real timestamps.
- `dmesg` may fail with permission denied when the kernel restricts it; use `sudo` or `journalctl -k`.
- `-p err` is "err and worse", not only err. Use `-p err..err` for exactly err.
- `-e` only works with the `less` pager. Use `-n` plus `--no-pager` in scripts.
- Vacuuming cannot recover space held by the active file, and `SystemMaxUse=` defaults to 10% of the filesystem (capped at 4G), so a full disk is rarely caused by the journal alone.

## Verify

- `journalctl -u UNIT -n 5 --no-pager` prints recent lines for a known unit; `journalctl --list-boots` lists at least the current boot.
- After step 12, reboot once, then `journalctl --list-boots` should show two or more boots and `ls /var/log/journal` should contain a machine-id directory.
- After vacuuming, run `journalctl --disk-usage` and compare with the earlier value.

## Related

- `man journalctl`, `man journald.conf`, `man systemctl`.

## Sources

- https://www.freedesktop.org/software/systemd/man/latest/journalctl.html
- https://www.freedesktop.org/software/systemd/man/latest/journald.conf.html
- https://www.freedesktop.org/software/systemd/man/latest/systemctl.html
- https://www.freedesktop.org/software/systemd/man/latest/systemd.time.html
- https://man7.org/linux/man-pages/man1/dmesg.1.html
