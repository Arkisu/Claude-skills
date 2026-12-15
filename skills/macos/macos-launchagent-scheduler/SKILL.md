---
name: macos-launchagent-scheduler
description: Run a script on a schedule, at login, or kept alive on a Mac with a per-user LaunchAgent (launchd plist). Use for "run this every hour on my Mac", "start script at login", "cron on macOS", "launchctl bootstrap", "agent works in terminal but not from launchd", or "launchctl load is deprecated".
---

# macOS per-user LaunchAgent scheduler

Turn a script into a launchd job that runs as you, in your GUI session, from `~/Library/LaunchAgents`.

## Steps

1. Make the script executable with a shebang (`chmod +x ~/bin/job.sh`). Use absolute paths inside it, because launchd gives jobs almost no environment.
2. Write `~/Library/LaunchAgents/<label>.plist`. Use a reverse-DNS label and name the file after it. Plist paths must be absolute (no `~`); replace `YOU` with your user name. Minimal interval job:
   ```xml
   <?xml version="1.0" encoding="UTF-8"?>
   <!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
   <plist version="1.0"><dict>
     <key>Label</key><string>com.example.myjob</string>
     <key>ProgramArguments</key><array><string>/Users/YOU/bin/job.sh</string></array>
     <key>StartInterval</key><integer>3600</integer>
     <key>RunAtLoad</key><true/>
     <key>StandardOutPath</key><string>/Users/YOU/Library/Logs/myjob.out.log</string>
     <key>StandardErrorPath</key><string>/Users/YOU/Library/Logs/myjob.err.log</string>
   </dict></plist>
   ```
   Pick the trigger you need:
   - `StartInterval`: every N seconds.
   - `StartCalendarInterval`: a dict of `Minute`, `Hour`, `Day`, `Weekday`, `Month` (omitted keys are wildcards, like cron); use an array of dicts for several times.
   - `RunAtLoad`: also run once when the agent is loaded, which includes every login.
   - `KeepAlive` (`<true/>`): restart whenever it exits, for daemons. Do not combine with a script that finishes quickly; launchd respawns it, throttled to once per 10 s (`ThrottleInterval`).
3. Set a PATH if the script calls anything outside `/usr/bin:/bin:/usr/sbin:/sbin`:
   ```xml
   <key>EnvironmentVariables</key><dict>
     <key>PATH</key><string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin</string>
   </dict>
   ```
   Alternatively use absolute paths to every tool in the script.
4. Lint it: `plutil -lint ~/Library/LaunchAgents/com.example.myjob.plist`. It must print `OK`; a malformed file otherwise only shows up as an unhelpful bootstrap error.
5. Load it into your GUI domain: `launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.example.myjob.plist`. No output means success.
6. Run it now to test without waiting for the schedule: `launchctl kickstart -k gui/$(id -u)/com.example.myjob` (`-k` kills a running instance first).
7. After editing the plist, reload: `launchctl bootout gui/$(id -u)/com.example.myjob`, then bootstrap again. launchd does not re-read the file while it is loaded.
8. Remove it: `launchctl bootout gui/$(id -u)/com.example.myjob`, then delete the plist.

## Gotchas

- `launchctl load` and `unload` are the legacy subcommands. They still exist but are superseded by `bootstrap` and `bootout`, which take an explicit domain. Use the new ones, though their errors can be vague (next bullet).
- `bootstrap` on an already-loaded label, or on a missing or invalid plist file, fails with the same vague `Bootstrap failed: 5: Input/output error`. Check `plutil -lint` and the path, then `launchctl print` to see whether it is already loaded (bootout first).
- The job's PATH was `/usr/bin:/bin:/usr/sbin:/sbin` in a test run. Homebrew tools, `python3` from pyenv, `node` and so on are not found, even though they work in your terminal. This is the usual cause of "works in Terminal, fails in launchd".
- `ProgramArguments` is an argv array, not a shell line: no pipes, `~`, `$VAR` or `&&`. For those, use `/bin/sh` `-c` `"..."` or put them in a script.
- `StartCalendarInterval` and `StartInterval` are independent and do not coordinate. If the Mac is asleep at the scheduled time, launchd runs the job once on wake (missed runs are coalesced), unlike cron which skips it. A powered-off Mac runs nothing.
- Logs: launchd creates a missing log directory. Logs are appended and never rotated.
- A LaunchAgent only runs while you are logged in (the `gui/<uid>` domain). For jobs that must run with nobody logged in, you need a LaunchDaemon in `/Library/LaunchDaemons` (root, not covered here).
- Files in `~/Library/LaunchAgents` are loaded automatically at the next login; you only need `bootstrap` for the current session.
- Scripts touching Desktop, Documents, or Downloads may need Full Disk Access or a privacy prompt granted to the interpreter (not tested here).

## Verify

```sh
launchctl print gui/$(id -u)/com.example.myjob | grep -E 'state|runs|last exit|run interval'
```

Expect `runs` to grow after a `kickstart` and `last exit code = 0`. Between runs `state = not running` is normal for interval jobs. Then check your log files and the script's real output. After `bootout`, the same `print` command must fail with `Could not find service ... in domain for user gui` (exit status 113).

## Related

`man launchd.plist` lists every key; `man launchctl` covers subcommands.
