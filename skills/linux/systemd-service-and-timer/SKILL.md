---
name: systemd-service-and-timer
description: Write a systemd service unit and timer so a script or app runs on boot, restarts on failure, or runs on a schedule. Use for "run my script on boot", "restart on crash", "systemd unit file", "replace cron with a timer", "OnCalendar", "systemctl enable --now", "user service linger".
---

# systemd service and timer

Checked against official docs; not run on Linux in this repo's CI.

For a developer or admin who wants a script or app to start at boot, restart when it fails, or run on a schedule on a systemd-based Linux server.

## Steps

1. Pick the executable and use its absolute path (`command -v mytool`). `ExecStart=` takes an absolute path or a bare name searched in a few fixed system dirs, never your shell `PATH`. It is not a shell: no pipes, redirects or `&`. Wrap those explicitly: `ExecStart=/bin/sh -c '...'`.
2. Write `/etc/systemd/system/myapp.service` (needs root):
   ```ini
   [Unit]
   Description=My app
   Wants=network-online.target
   After=network-online.target

   [Service]
   Type=simple
   User=myapp
   WorkingDirectory=/opt/myapp
   EnvironmentFile=-/etc/myapp/env
   ExecStart=/usr/bin/python3 /opt/myapp/main.py
   Restart=on-failure
   RestartSec=5

   NoNewPrivileges=true
   ProtectSystem=strict
   ProtectHome=true
   PrivateTmp=true
   StateDirectory=myapp

   [Install]
   WantedBy=multi-user.target
   ```
   - `Type=simple` is for a process that stays in the foreground. Use `oneshot` for run-and-exit jobs (the right type for anything a timer triggers). Use `forking` only if the program daemonizes itself.
   - `Restart=on-failure` restarts on non-zero exit, unclean signals, timeouts and watchdog failures, not on a clean exit (SIGHUP, SIGINT, SIGTERM and SIGPIPE count as clean). `always` also restarts clean exits. The default is `no`, and the default `RestartSec` is 100 ms, so set it to avoid a tight crash loop.
   - `User=` must already exist (create it with `useradd --system`) unless you use `DynamicUser=yes`.
   - `EnvironmentFile=` holds `KEY=value` lines (`#` comments allowed). The leading `-` makes a missing file non-fatal. Without it, a missing file stops the service from starting. The path must be absolute and `$HOME` is not expanded.
   - `ProtectSystem=strict` makes the whole filesystem read-only except `/dev`, `/proc`, `/sys`. Write via `StateDirectory=` (creates `/var/lib/myapp`, owned by `User=`) or `ReadWritePaths=`. `NoNewPrivileges=` blocks setuid and file-capability escalation.
3. Check the file: `systemd-analyze verify /etc/systemd/system/myapp.service`. It flags unknown directives and a missing or non-executable `ExecStart` binary. Its exit status stays 0 on warnings, so read the output rather than relying on `$?`.
4. Load and start: `sudo systemctl daemon-reload` (re-reads unit files; required after every edit), then `sudo systemctl enable --now myapp.service`. Plain `enable` only creates the boot symlink, and `--now` also starts it.
5. Look at it: `systemctl status myapp` (state plus the last 10 log lines), `journalctl -u myapp -f` (follow logs), `sudo systemctl restart myapp` after config changes.
6. Optional hardening score: `systemd-analyze security myapp.service` rates exposure 0.0 to 10.0, where lower is more sandboxed. Add options until the unneeded ones stop appearing.

### Scheduled job (timer)

7. Make `/etc/systemd/system/backup.service` with `Type=oneshot` and an `ExecStart=`. Leave out `[Install]` and `Restart=` (`oneshot` rejects `Restart=always`).
8. Make `/etc/systemd/system/backup.timer` with the same base name, so it activates `backup.service` by default:
   ```ini
   [Unit]
   Description=Nightly backup

   [Timer]
   OnCalendar=*-*-* 02:30:00
   Persistent=true
   RandomizedDelaySec=10min

   [Install]
   WantedBy=timers.target
   ```
9. Test the expression before relying on it: `systemd-analyze calendar --iterations=3 '*-*-* 02:30:00'` prints the normalized form and the next elapse times. Common forms are `daily`, `weekly`, and `Mon..Fri 09:00`.
10. `sudo systemctl daemon-reload && sudo systemctl enable --now backup.timer`. Enable the `.timer`, not the service. Check with `systemctl list-timers` (NEXT, LAST, ACTIVATES columns) and run once on demand with `sudo systemctl start backup.service`.

Relative alternatives: `OnBootSec=5min` (after boot) and `OnUnitActiveSec=1h` (after the job last started).

### Why a timer over cron

- `Persistent=true` stores the last trigger time on disk, so a run missed while the machine was off fires at the next boot. Cron without anacron skips it. `Persistent=` only applies to `OnCalendar=` timers.
- Output and exit status land in the journal (`journalctl -u backup`), and the job inherits the same sandboxing, `User=` and `EnvironmentFile=` as any service.
- `RandomizedDelaySec` spreads load across many hosts. Run the job by hand with `systemctl start` in the exact environment the timer uses.

### User units (no root)

11. Put units in `~/.config/systemd/user/`, use `WantedBy=default.target` (the user manager's main target), and drop `User=`. Run `systemctl --user daemon-reload` and `systemctl --user enable --now myapp.service`, with `journalctl --user -u myapp` (the man page says `--user` only works if persistent logging is enabled).
12. User units normally stop at logout and start at login. To run from boot and survive logout, run `sudo loginctl enable-linger <username>`.

## Gotchas

- `ExecStart=` with a relative or bare path to something outside the standard bin dirs fails to start. Use the absolute path.
- `$VAR` in `ExecStart=` is systemd's own expansion, not the shell's. `$$` writes a literal dollar sign. Unknown variables become empty.
- A service enabled but never `daemon-reload`ed after editing keeps running the old definition.
- `ProtectSystem=strict` with an app that writes elsewhere gives "read-only file system" errors. Add the directory to `ReadWritePaths=`. `ProtectHome=true` hides `/home`, so do not put `WorkingDirectory=` or data there.
- `network-online.target` only helps if you both `Want=` and order `After=` it. `After=` alone has no effect. It covers boot-time setup only, not later outages.
- Secrets in `Environment=` or `EnvironmentFile=` are visible to anyone who can query the manager. Prefer `LoadCredential=` for real secrets, and `chmod 600` the env file.
- A crash loop is cut off by the start-rate limit (`StartLimitIntervalSec=` and `StartLimitBurst=`, both in `[Unit]`).
- Timers fire within `AccuracySec` (default 1 min) of the target time. Set it lower only if you need to.

## Verify

- `systemd-analyze verify` prints no warnings for each unit file.
- `systemctl is-enabled myapp` prints `enabled` and `systemctl status myapp` shows `active (running)`.
- Kill the main process (`sudo kill -9 $(systemctl show -p MainPID --value myapp)`), wait `RestartSec`, and confirm status shows a new PID.
- For timers, `systemctl list-timers` shows the timer with a NEXT time. After `systemctl start backup.service`, `journalctl -u backup` shows the run.

## Sources

- https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html
- https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html
- https://www.freedesktop.org/software/systemd/man/latest/systemd.timer.html
- https://www.freedesktop.org/software/systemd/man/latest/systemd.unit.html
- https://www.freedesktop.org/software/systemd/man/latest/systemd.special.html
- https://www.freedesktop.org/software/systemd/man/latest/systemctl.html
- https://www.freedesktop.org/software/systemd/man/latest/systemd-analyze.html
- https://www.freedesktop.org/software/systemd/man/latest/loginctl.html
