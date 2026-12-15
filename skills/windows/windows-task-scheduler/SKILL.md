---
name: windows-task-scheduler
description: Run a script on a schedule or at logon on Windows with schtasks or the ScheduledTasks PowerShell cmdlets. Use for "run this daily", "run at logon", "schtasks /create", "run whether user is logged on or not", task shows 0x1 or 0x41301, "task ran but did nothing", wrong working directory.
---

# Windows Task Scheduler recipes

Checked against official docs; not run on Windows in this repo's CI.

For anyone who needs a script or program to start by itself on a schedule or at logon, and needs to know why it did not run.

## Steps

1. Pick the account first, because it decides what the task can do.
   - Your own account, only while you are logged on: add `/IT`.
   - Your account, logged on or not: needs your password at creation (step 3).
   - `SYSTEM`: no password, no desktop, no user profile or mapped drives. Best for services-like jobs.
2. Create a daily task. Use an absolute path to the program, because schtasks does not check it and assumes `System32` for a bare name:
   ```
   schtasks /Create /SC DAILY /TN "Nightly Backup" /TR "C:\Scripts\backup.cmd" /ST 02:00 /F
   ```
   `/ST` is 24-hour `HH:mm`. `/F` replaces an existing task of the same name without asking. Use `/TN "Folder\Name"` to put it in a Task Scheduler folder.
3. Run as another user, elevated, or whether logged on or not:
   ```
   schtasks /Create /SC DAILY /TN "Nightly Backup" /TR "C:\Scripts\backup.cmd" /ST 02:00 /RU DOMAIN\me /RL HIGHEST /F
   schtasks /Create /SC DAILY /TN "Nightly Backup" /TR "C:\Scripts\backup.cmd" /ST 02:00 /RU SYSTEM /RL HIGHEST /F
   ```
   Omit `/RP` and schtasks prompts for the password, which keeps it out of shell history. `/RL HIGHEST` means "run with highest privileges" (elevated); the default is `LIMITED`. Only an administrator can create tasks. Do not pass `/RP` with `/RU SYSTEM`.
4. At logon instead of a time:
   ```
   schtasks /Create /SC ONLOGON /TN "Start Sync" /TR "C:\Tools\sync.exe" /DELAY 0000:30 /F
   ```
   `ONLOGON` fires whenever any user logs on; `/DELAY` is `mmmm:ss` and only valid for ONSTART, ONLOGON and ONEVENT.
5. Quote `/TR` when the path or its arguments contain spaces. The Learn schtasks-create page does not document how to escape quotes inside `/TR`, so backslash-escaped inner quotes (shown below) are unverified and may fail. Prefer a `.cmd` or `.ps1` wrapper file whose path has no spaces, or the PowerShell cmdlets below. Unverified form:
   ```
   schtasks /Create /SC DAILY /TN "Report" /ST 07:30 /TR "\"C:\Program Files\My App\run.exe\" --out \"C:\Reports\daily\"" /F
   ```
   For a PowerShell script use `powershell.exe` and `-File`:
   ```
   /TR "powershell.exe -NoProfile -ExecutionPolicy Bypass -File \"C:\My Scripts\job.ps1\""
   ```
   The docs cap the `/TR` path at 262 characters. For several programs, or a working directory, point `/TR` at one `.cmd` file that does `cd /d C:\work` and then calls them.
6. Test now without waiting for the schedule, and read the result:
   ```
   schtasks /Run /TN "Nightly Backup"
   schtasks /Query /TN "Nightly Backup" /V /FO LIST
   ```
   `/Run` ignores the schedule and does not move the next run time. In the verbose list read `Status`, `Last Run Time`, `Last Result`, `Next Run Time`, `Run As User`, `Logon Mode`, `Task To Run` and `Start In`.
7. Remove it. This deletes only the task, not the program, and does not stop a running instance:
   ```
   schtasks /Delete /TN "Nightly Backup" /F
   ```

## PowerShell equivalent

The cmdlets give you a working directory, restart and battery settings, and no quoting puzzle, since `-Execute` and `-Argument` are separate values:

```powershell
$action  = New-ScheduledTaskAction -Execute 'powershell.exe' `
  -Argument '-NoProfile -File "C:\My Scripts\job.ps1"' -WorkingDirectory 'C:\My Scripts'
$trigger = New-ScheduledTaskTrigger -Daily -At 2am        # or: -AtLogOn
$set     = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 1) `
  -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName 'Nightly Job' -Action $action -Trigger $trigger -Settings $set `
  -User "$env:USERDOMAIN\$env:USERNAME" -Password (Get-Credential).GetNetworkCredential().Password -RunLevel Highest -Force
Start-ScheduledTask -TaskName 'Nightly Job'
Get-ScheduledTaskInfo -TaskName 'Nightly Job' | Select LastRunTime, LastTaskResult, NextRunTime
```

- `Get-Credential` prompts without echoing the password; `Read-Host 'Password'` would echo it on screen.
- `-StartWhenAvailable` runs a missed job (PC was off at 2am) as soon as possible afterward.
- For SYSTEM, use `$p = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest` and pass `-Principal $p` in place of `-User/-Password/-RunLevel`.
- `-Password` takes a plain string and is ignored for SYSTEM, LOCALSERVICE and NETWORKSERVICE. The `-Principal` parameter set has no `-Password`, so a "run whether logged on or not" task must use `-User -Password`.
- `Unregister-ScheduledTask -TaskName 'Nightly Job' -Confirm:$false` deletes it.

## Gotchas

- Task Scheduler starts programs in `%windir%\system32` unless `-WorkingDirectory` is set (`/Query /V` shows it as `Start In`). `schtasks /Create` has no start-in switch, so relative paths break. Use absolute paths, or a `.cmd` wrapper with `cd /d`.
- "Run whether user is logged on or not" is the Password logon type: the password must be supplied at registration, and when you change or expire that password the task silently stops running until you re-save it. `/NP` (no stored password) runs with local resources only, so no network shares.
- schtasks never checks the program path or the password. A typo creates a "successful" task that fails at run time.
- Last Result decoding: `0x0` / `0` success. `0x1` is normally the program's own exit code 1 (generic failure; the task started fine, your script failed), so run the command by hand under the same account. `0x41301` (267009) means currently running, `0x41303` has not run yet, `0x41306` was terminated, `0x41302` disabled. `0x8004131F` is an instance already running, `0x80041326` task disabled. schtasks prints decimal unless you pass `/HRESULT`; in PowerShell use `'{0:X}' -f $info.LastTaskResult`. The 0x4130x and 0x8004xxxx values come from Microsoft's constants list; "exit code 1 shows as 0x1" is general practice, not stated on Learn.
- Task history is often off, so the History tab is empty and you cannot see why a run failed. In Task Scheduler select "Task Scheduler (Local)", then Action, then "Enable All Tasks History". It is all tasks or none.
- `schtasks /Delete /TN *` deletes every task on the machine, including other users'. Always give a full name.
- `/SD` and `/ED` date formats follow the machine's regional Short date setting, so a script that works on a US machine can fail on a UK one.
- Security: SYSTEM is fully privileged, so make the script file and its folder writable only by administrators, or any user who can edit them gets SYSTEM. `-ExecutionPolicy Bypass` only skips the execution-policy check; it is not a security boundary.
- A SYSTEM task has no desktop: nothing it opens is visible, and `/IT` has no effect on it.
- The Task Scheduler Service log `%SystemRoot%\SchedLgU.txt` is the place Microsoft points to for tasks that do not start.

## Verify

1. `schtasks /Query /TN "<name>" /V /FO LIST` shows the expected `Run As User`, `Task To Run`, `Start In` and a `Next Run Time` that is not `N/A`.
2. `schtasks /Run /TN "<name>"`, wait, query again: `Last Result` is `0` (not `267009`, which is still running) and the script's own output or log file exists.
3. For the logged-off case, sign out, wait for the schedule, sign in, and confirm `Last Run Time` moved.

## Sources

- https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/schtasks-create
- https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/schtasks-query
- https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/schtasks-run
- https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/schtasks-delete
- https://learn.microsoft.com/en-us/powershell/module/scheduledtasks/register-scheduledtask
- https://learn.microsoft.com/en-us/powershell/module/scheduledtasks/new-scheduledtaskaction
- https://learn.microsoft.com/en-us/powershell/module/scheduledtasks/new-scheduledtasktrigger
- https://learn.microsoft.com/en-us/powershell/module/scheduledtasks/new-scheduledtasksettingsset
- https://learn.microsoft.com/en-us/powershell/module/scheduledtasks/new-scheduledtaskprincipal
- https://learn.microsoft.com/en-us/powershell/module/scheduledtasks/get-scheduledtaskinfo
- https://learn.microsoft.com/en-us/windows/win32/taskschd/principal-logontype
- https://learn.microsoft.com/en-us/windows/win32/taskschd/task-scheduler-error-and-success-constants
- https://learn.microsoft.com/en-us/answers/questions/2659556/how-do-i-undisable-history-in-the-task-scheduler
