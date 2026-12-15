---
name: macos-keep-awake-power
description: Keep a Mac awake for a long job with caffeinate, or find out why it will not sleep (or sleeps too soon) using pmset assertions and logs. Use for "keep my Mac awake", "stop sleep during a build/download", "why won't my Mac sleep", "what is preventing sleep", "pmset assertions".
---

# macOS keep-awake and sleep diagnosis

Hold the Mac awake only while a job runs, and read power assertions to see who else is holding it awake.

## Steps

1. Wrap the job so the hold ends with it: `caffeinate -i ./long-job.sh`. `-i` blocks idle sleep, which is the default if you pass no flag. The wrapped command's exit code is passed through (verified: `caffeinate -i sh -c 'exit 7'` exits 7).
2. Already running job? Attach by pid: `caffeinate -i -w <pid>`. It releases when that pid exits. `-w` is ignored if you also give a command.
3. Pick flags for what must stay on:
   - `-i` system idle sleep (enough for builds, downloads, scripts).
   - `-d` display sleep (screen stays lit).
   - `-s` system sleep, honoured only on AC power (lid-close sleep on AC).
   - `-m` disk idle sleep.
   - `-u` declares user activity and wakes the display; without `-t` it holds 5 seconds.
   - `-t <seconds>` auto-release timer. It is ignored when you wrap a command.
   Combine them: `caffeinate -dis -t 3600`.
4. Run it in the background for an open-ended hold: `caffeinate -i & echo $!`, then `kill <that pid>` when done.
5. See current holds: `pmset -g assertions`. The top block counts each assertion type system-wide; "Listed by owning process" names the pid, age, assertion name and any timeout.
6. Read the types:
   - `PreventUserIdleSystemSleep`: blocks idle sleep (caffeinate -i, audio playback, Handoff, powerd while the display is on).
   - `PreventUserIdleDisplaySleep`: screen stays on (`-d`, video playback).
   - `PreventSystemSleep`: blocks all sleep, AC only (`-s`).
   - `UserIsActive`: recent input; resets the idle timers.
   - `NetworkClientActive`, `BackgroundTask`, `ApplePushServiceTask`, `SoftwareUpdateTask`, `ExternalMedia`: housekeeping holds that normally clear on their own.
   - `SystemIsActive`: a short hold from a daemon such as cloudd; it carries a timeout.
7. Check which settings apply: `pmset -g` shows live values; the `sleep` line ends with "(sleep prevented by ...)" naming the blockers. `pmset -g custom` shows per-source values (Battery Power, AC Power). `pmset -g batt` shows charge and the current source.
8. Review history: `pmset -g log` dumps a large event log (about 22k lines here) from /var/log/powermanagement. Filter it: `pmset -g log | grep -E "Sleep|Wake|Assertions" | tail -40`. Look for `Created`/`Released` assertion lines, the `Sleep`/`Wake` entries, and wake reasons.
9. Quick counters: `pmset -g stats` prints Sleep Count, Dark Wake Count and User Wake Count.
10. Fix the blocker you found: quit or pause the owning app (the pid is listed), or stop your own `caffeinate`. Changing sleep timers is `sudo pmset -a sleep 0` (not run here, needs admin and alters system settings; revert with the old value from `pmset -g`).

## Gotchas

- `caffeinate -s` creates the assertion on battery too, but it has no effect there; use `-i` for battery jobs.
- (Not run here.) Closing the lid on battery sleeps the Mac regardless of `-i` and `-d`. Keeping it awake lid-closed needs AC (`-s`) plus, on a laptop, usually an external display.
- `-u -t N` only wakes the display for N seconds; it does not keep the Mac awake after that.
- `pmset -g pslog` and `pmset -g assertionslog` stream forever; do not run them in a script without a kill.
- A stale `caffeinate` from an earlier terminal shows up as an owner in `pmset -g assertions` ("caffeinate command-line tool"). Check its pid before killing, and only kill your own.
- Long holds drain a battery: `pmset -g batt` before and after.
- The man page SYNOPSIS omits `-m`, but the option list and the tool accept it.

## Verify

Run `caffeinate -dis -t 6 &` then `pmset -g assertions`: expect `PreventUserIdleSystemSleep`, `PreventUserIdleDisplaySleep` and `PreventSystemSleep` entries owned by `caffeinate`, with "Timeout will fire in N secs". After 6 seconds the entries are gone. For `-w`: `sleep 3 & caffeinate -i -w $!` returns when the sleep ends.

## Related

`man caffeinate`, `man pmset`.
