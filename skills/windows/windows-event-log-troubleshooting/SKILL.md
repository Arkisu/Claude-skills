---
name: windows-event-log-troubleshooting
description: Diagnose a Windows crash, failed service or unexpected reboot from the event logs with Get-WinEvent FilterHashtable, wevtutil, Get-Service and sc.exe. Use for "why did my PC restart", "app keeps crashing", "service stopped", "kernel-power 41", "find errors in the event log", or exporting logs to share.
---

# Windows event log troubleshooting

Checked against official docs; not run on Windows in this repo's CI.

For anyone diagnosing a crash, a service that failed, or an unexpected reboot on Windows, who needs the few relevant events out of a huge log, fast.

## Steps

1. Open PowerShell as Administrator when you can. Reading Security needs it, and non-elevated sessions can fail to read some logs.
2. Pull recent errors with a hashtable filter, not a pipeline:
   ```powershell
   Get-WinEvent -FilterHashtable @{
     LogName='System','Application'; Level=1,2; StartTime=(Get-Date).AddDays(-2)
   } | Select-Object TimeCreated, Id, ProviderName, Message -First 30
   ```
   Level 1 is Critical, 2 is Error (3 Warning, 4 Informational). Use numbers; strings error. Microsoft documents filters as applied while events are retrieved, whereas `Get-WinEvent -LogName X | Where-Object ...` retrieves everything and then filters, which is slow on large logs. `LogName` and `ProviderName` take arrays and wildcards; each key may appear once.
3. Narrow by id or source once you see a pattern: add `Id=41,6008` or `ProviderName='Service Control Manager'`. Add `-MaxEvents 20` to cap output. Results are newest first.
4. Read one event fully. `Message` is the rendered text; `Properties` holds the raw insert values in order:
   ```powershell
   $e = Get-WinEvent -FilterHashtable @{LogName='Application'; Id=1000} -MaxEvents 1
   $e.Message
   $i=0; $e.Properties | ForEach-Object { '{0}: {1}' -f $i++, $_.Value }
   ```
   Print the indexed list first and read positions off it; do not hardcode indexes from memory, they differ per event id and Windows version. Pipe `$e | Format-List *` to see everything, including `ProviderName` and `LevelDisplayName`.
5. Match the event ids to the story (sources from Microsoft Learn's reboot-troubleshooting article unless noted):
   - 41, Kernel-Power: rebooted without a clean shutdown (hang, crash or power loss). It names no cause by itself; check its details for bugcheck data.
   - 6008, EventLog: "The previous system shutdown at <time> was unexpected." Usually pairs with 41.
   - 1001, WER-SystemErrorReporting: rebooted from a bugcheck (blue screen), with the stop code and dump path.
   - 1074, User32: a clean, requested restart or shutdown, with process and reason. A normal reboot shows 1074; an unexpected one usually does not.
   - 1000, Application Error (Application log): an app crashed. Learn's crash-troubleshooting article treats the Error-level 1000 as the crash record. Read the faulting module as well as the app name.
   - 7034, Service Control Manager: a service terminated unexpectedly. 7036: a service entered the running or stopped state, so a 7034 followed by a 7036 "running" for the same service means it recovered. 7045: a service was installed, which is useful when a new driver precedes crashes.
   - 4624 / 4625, Security: successful / failed logon. 4625 carries `Status`, `SubStatus` and `LogonType`. Admin only.
6. For services, check current state against the log:
   ```powershell
   Get-Service -Name 'wuauserv','Spooler' | Format-Table Status, StartType, Name
   Get-Service | Where-Object Status -eq 'Stopped' | Where-Object StartType -eq 'Automatic'
   sc.exe query wuauserv
   sc.exe query state= all
   ```
   Automatic services that are stopped are the first suspects. Use `sc.exe`, not `sc`: in Windows PowerShell `sc` is an alias of `Set-Content` (per an archived Microsoft blog), so a bare `sc query` misbehaves. In `sc.exe` options a space after `=` is required (`state= all`).
7. With no PowerShell, use `wevtutil`:
   ```
   wevtutil qe System /c:20 /rd:true /f:text
   wevtutil qe System /c:20 /rd:true /f:text /q:"*[System[(Level=1 or Level=2)]]"
   ```
   `/c` is max events, `/rd:true` newest first, `/f:text` readable output (`/f:xml` for raw), `/q` an XPath filter. `wevtutil el` lists log names; `wevtutil gli System` shows log status.
8. Check the log is not the problem: `Get-WinEvent -ListLog System,Application,Security | Select-Object LogName, RecordCount, FileSize, MaximumSizeInBytes, LogMode, IsEnabled`. A tiny circular log may have already overwritten the crash you want.
9. Cross-check visually with Reliability Monitor (`perfmon /rel`): a day-by-day stability timeline of app crashes, Windows failures and installs, good for spotting "it started after update X".
10. Export evidence before it rolls over or before you clear anything:
    ```
    wevtutil epl System %USERPROFILE%\Desktop\system.evtx /ow:true
    ```
    Read it back anywhere with `Get-WinEvent -Path .\system.evtx -FilterHashtable @{...}` (Path may sit in the hashtable) or `-Path file -MaxEvents 50`.

## Gotchas

- A `FilterHashtable` with no matches writes an error ("No events were found...") instead of returning an empty list. In scripts add `-ErrorAction SilentlyContinue`, and do not read the message as "log is empty" without checking the filter. Wrap in try/catch if it matters.
- Do not put `Level=1,2` on the Security log. Audit events such as 4625 are logged at level 0 (LogAlways), so the filter hides them. Use `Id=4625` or the `Keywords` key (AuditFailure is 4503599627370496).
- `ProviderName` is the Source column in Event Viewer, but not always exactly: Defrag's provider is `Microsoft-Windows-Defrag`. Check the Details tab if a filter returns nothing.
- Event ids are only unique per provider. 1000 and 1001 exist under several sources, so filter on provider too.
- Event 41 alone does not say why. Look at the 1001 bugcheck, driver or update installs just before (7045, WindowsUpdateClient), and the hardware around it. A hard power loss may log only 6008.
- `-FilterHashtable` data keys are case-sensitive when they fall through as event-data names; named-data queries need PowerShell 6 or later.
- Remote logs: `Get-WinEvent -ComputerName` needs the Event Log remote-access firewall rule; it does not use PowerShell remoting.
- `wevtutil cl` clears logs. Never run it during an investigation unless you exported first (`/bu:` backs up).

## Verify

- `Get-WinEvent -ListLog System | Select-Object RecordCount, IsEnabled` returns a nonzero count and `True`.
- Your filter returns events with the ids you expect (`... | Group-Object Id -NoElement | Sort-Object Count -Descending`).
- For a reboot, you can name the pair: 1074 then clean restart, or 41 + 6008 (+ 1001 if a bugcheck) for an unexpected one, and the time it happened.
- The exported `.evtx` opens with `Get-WinEvent -Path` and returns the same count.

## Related

- Reliability Monitor and Event Viewer (`eventvwr.msc`) for the GUI view of the same logs.

## Sources

- https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.diagnostics/get-winevent
- https://learn.microsoft.com/en-us/powershell/scripting/samples/creating-get-winevent-queries-with-filterhashtable
- https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/wevtutil
- https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/sc-query
- https://learn.microsoft.com/it-it/archive/blogs/josebda/using-windows-powershell-to-run-old-command-line-tools-and-their-weirdest-parameters (archived blog: `sc` alias)
- https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.management/get-service
- https://learn.microsoft.com/en-us/troubleshoot/windows-server/performance/troubleshoot-unexpected-reboots-system-event-logs
- https://learn.microsoft.com/en-us/troubleshoot/windows-server/performance/troubleshoot-application-service-crashing-behavior
- https://learn.microsoft.com/en-us/previous-versions/windows/it-pro/windows-10/security/threat-protection/auditing/event-4625
- https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/perfmon
