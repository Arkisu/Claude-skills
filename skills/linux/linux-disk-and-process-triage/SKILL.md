---
name: linux-disk-and-process-triage
description: Triage a Linux machine that is out of disk space or running slow. Covers df/inodes, finding big files with du and find, deleted-but-open files (lsof +L1), safe cleanup, then CPU, memory, I/O, OOM kills, load average and ulimit. Use for "disk full", "no space left on device", "server is slow", "what is eating memory".
---

# Linux disk and process triage

Checked against official docs; not run on Linux in this repo's CI.

For an admin whose Linux box is out of disk or sluggish: find what is full, free it safely, then find what is hogging CPU, memory or I/O. Commands are GNU/Linux. On macOS/BSD, `du --max-depth` and `ps --sort` do not exist (BSD `du` uses `-d 1`; BSD `ps` has no `--sort`), so do not paste these there.

## Steps

1. Which filesystem is full: `df -h`. Add `-x tmpfs -x devtmpfs` to hide RAM filesystems. Work on the mount that shows 100% Use.
2. Rule out inodes: `df -i`. If `IUse%` is 100% while `df -h` has free space, the disk is full of tiny files (session files, mail queues, cache dirs). Find the directory with the most entries instead of the most bytes: `for d in /var/*; do echo "$(find "$d" -xdev 2>/dev/null | wc -l) $d"; done | sort -n | tail`.
3. Drill down by size, staying on one filesystem: `du -xh --max-depth=1 /var 2>/dev/null | sort -h | tail -15`. Repeat on the largest directory. `-x` stops `du` crossing into other mounts; `sort -h` orders `K/M/G` suffixes correctly. If `ncdu` is installed, `ncdu -x /var` does this interactively.
4. List the big files: `find / -xdev -type f -size +500M -exec ls -lh {} + 2>/dev/null`. `-xdev` skips other mounts. `+500M` means more than 500 MiB, with sizes rounded up to the unit.
5. If `df` says full but `du` totals far less, a deleted file is still held open: `lsof +L1`. It lists open files with link count below 1 (unlinked). The PID and size columns show the culprit. Restart the service (or truncate via `: > /proc/<PID>/fd/<FD>` as root) to release the space. Deleting a file never frees blocks while a process holds it open.
6. Clean safely, smallest risk first:
   - Journal: `journalctl --disk-usage`, then `sudo journalctl --vacuum-size=500M` or `--vacuum-time=2weeks`. This removes only archived journal files.
   - Package cache: `sudo apt clean` (Debian/Ubuntu) or `sudo dnf clean all` (Fedora/RHEL).
   - Old rotated logs in `/var/log` (`*.gz`, `*.1`): delete those; truncate live logs with `: > file` rather than `rm`, so the writer keeps a valid handle.
   - Docker: `docker system df` first. `docker system prune` removes stopped containers, unused networks, dangling images and build cache. `-a` also removes every unused image and `--volumes` removes unused anonymous volumes, which can destroy data. Read the confirmation list before answering y.
7. Slow machine, first look: `uptime` (load averages for 1, 5, 15 minutes) and `free -h`. Load counts tasks that are runnable or in uninterruptible disk wait, so compare it to the CPU count (`nproc`). Load of 4 on 4 cores is full; on 64 cores it is idle. High load with low CPU use usually means I/O wait.
8. Memory: read the `available` column of `free -h`, not `free`. Linux fills spare RAM with page cache (`buff/cache`), which is reclaimable. Top consumers: `ps aux --sort=-%mem | head -10`. By CPU: `ps aux --sort=-%cpu | head -10`.
9. Live view: `top` (press `M` to sort by memory, `P` by CPU) or `htop` if installed. For a script or log, use `top -b -n 1 | head -20`.
10. Is it swapping or waiting on disk: `vmstat 1 5`. Ignore the first line (averages since boot). `r` is runnable tasks, `b` is tasks blocked on I/O, non-zero `si`/`so` is active swapping, high `wa` is CPU time waiting on I/O.
11. Which device: `iostat -x 1 5` (from the `sysstat` package; add `-z` to hide idle devices). Sustained high `await` (ms per request) or `%util` near 100 on a single spinning disk marks it saturated. `%util` is not meaningful for SSD/NVMe or RAID, which serve requests in parallel, so lean on `await`.
12. Was something killed for memory: `sudo dmesg -T | grep -iE 'out of memory|oom'` or `journalctl -k -b | grep -iE 'out of memory|oom'` (`-k` kernel messages, `-b` this boot; use `-b -1` for the previous boot). The kernel picks a victim by memory score and sends SIGKILL, so the app's own log shows nothing. Fix with a memory limit, more RAM/swap, or fixing the leak.
13. Limits: `ulimit -a` shows the current shell's limits; `ulimit -n` is open files. "Too many open files" is this limit, not disk. For a running process read `/proc/<PID>/limits`; for a systemd service set `LimitNOFILE=` in its unit.

## Gotchas

- `df -h` and `du` disagree for three common reasons: deleted-but-open files (step 5), data hidden under a mount point (a directory later used as a mount; bind-mount `/` elsewhere to see it), and root-reserved blocks, which make `Avail` smaller than `Size - Used`.
- `du` run without `-x` on `/` wanders into `/proc`, network mounts and other disks and takes forever.
- `find -size +500M` without `-type f` can also match directories.
- Sparse files (e.g. VM images) show a size larger than their disk use; `-type f` does not exclude them. Compare `ls -l` with `du`.
- `rm` on a huge live log frees nothing until the process closes it; truncate instead.
- `free` showing little "free" memory is normal. Only low `available` plus swap activity is a problem.
- `ps aux` `%CPU` is lifetime average per process, not current. Use `top` for current use.
- Journal vacuum only trims archived files; a journal still at its cap needs `SystemMaxUse=` in `journald.conf`.

## Verify

Re-run `df -h` and `df -i` on the affected mount: `Use%` dropped and `Avail` grew. Re-run `lsof +L1`: nothing large remains. For slowness, `vmstat 1 5` shows `wa`, `si`, `so` back near 0 and `r` at or below `nproc`.

## Related

Service-level diagnosis with `systemctl status` and `journalctl -u <unit>`.

## Sources

- https://man7.org/linux/man-pages/man1/df.1.html
- https://man7.org/linux/man-pages/man1/du.1.html
- https://man7.org/linux/man-pages/man1/find.1.html
- https://man7.org/linux/man-pages/man8/lsof.8.html
- https://man7.org/linux/man-pages/man1/journalctl.1.html
- https://man7.org/linux/man-pages/man1/ps.1.html
- https://man7.org/linux/man-pages/man1/free.1.html
- https://man7.org/linux/man-pages/man1/top.1.html
- https://man7.org/linux/man-pages/man8/vmstat.8.html
- https://man7.org/linux/man-pages/man1/iostat.1.html
- https://man7.org/linux/man-pages/man5/proc_loadavg.5.html
- https://docs.docker.com/reference/cli/docker/system/prune/
