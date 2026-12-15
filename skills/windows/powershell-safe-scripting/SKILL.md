---
name: powershell-safe-scripting
description: Write PowerShell scripts that fail loudly and can be dry-run. Strict mode, ErrorActionPreference Stop, try/catch/finally, -WhatIf and -Confirm, parameter validation, native command quoting, $LASTEXITCODE vs $?, ConvertTo-Json depth, execution policy, PS 5.1 vs 7, PSScriptAnalyzer. Use for "script fails silently", "make it safe", "add -WhatIf".
---

# PowerShell safe scripting

Checked against official docs; not run on Windows in this repo's CI.

For anyone writing PowerShell that deletes, moves, installs or calls other programs, and who needs it to stop at the first real problem and offer a dry run.

## Steps

1. Start every script with a strict header. Defaults hide mistakes: a typo in a variable name silently becomes `$null`, and most cmdlet errors only print and continue.
   ```powershell
   #Requires -Version 5.1
   [CmdletBinding(SupportsShouldProcess, ConfirmImpact = 'High')]
   param(
       [Parameter(Mandatory)][ValidateScript({ Test-Path -LiteralPath $_ -PathType Container })][string]$Path,
       [ValidateRange(1, 365)][int]$OlderThanDays = 30
   )
   Set-StrictMode -Version Latest
   $ErrorActionPreference = 'Stop'
   ```
   `Set-StrictMode` makes uninitialized variables, missing properties and out-of-range array indexes terminating errors. `Latest` is not deterministic (a newer PowerShell may add rules), so pin `-Version 3.0` for scripts you ship to unknown hosts. `Set-StrictMode` goes after `param`, which must be the first statement after attributes and `#Requires`.

2. Understand which errors `Stop` converts. Non-terminating errors (most cmdlet failures) print and continue by default; `$ErrorActionPreference = 'Stop'` makes them terminating so `try/catch` can see them. Override one call with `-ErrorAction`, for example `Get-Item $p -ErrorAction SilentlyContinue` for a deliberate existence check.

3. Wrap the risky section in `try/catch/finally`. `finally` runs on success, error and Ctrl+C, so put cleanup (temp files, `Dispose()`) there. Catch specific exception types first, a general `catch` last. In `catch`, `$_` is the ErrorRecord; rethrow with a bare `throw` to keep the stack.
   ```powershell
   try { Remove-Item -LiteralPath $target -Recurse }
   catch [System.UnauthorizedAccessException] { Write-Error "Denied: $target"; exit 2 }
   finally { if ($tmp) { Remove-Item -LiteralPath $tmp -ErrorAction SilentlyContinue } }
   ```

4. Gate every change behind `$PSCmdlet.ShouldProcess`, right next to the change, once per item. With `SupportsShouldProcess`, `-WhatIf` makes it return `$false` and print what would happen; `-Confirm` prompts. Do not test `$WhatIf` yourself, the variable does not exist.
   ```powershell
   foreach ($f in Get-ChildItem -LiteralPath $Path -File | Where-Object LastWriteTime -lt (Get-Date).AddDays(-$OlderThanDays)) {
       if ($PSCmdlet.ShouldProcess($f.FullName, 'Delete')) { Remove-Item -LiteralPath $f.FullName }
   }
   ```
   `ConfirmImpact = 'High'` prompts by default because `$ConfirmPreference` defaults to `High`; callers skip it with `-Confirm:$false`. Use `-LiteralPath` so `[` and `*` in names are not treated as wildcards.

5. Validate input in the `param` block, not in the body: `ValidateSet`, `ValidateRange`, `ValidatePattern`, `ValidateNotNullOrEmpty`, `ValidateScript`, and `Mandatory`. A bad value then fails before any work starts.

6. Quote on purpose. Single quotes are literal; double quotes expand `$var` and `$(...)`. Never build a command string for `Invoke-Expression`; pass values as separate arguments and call with `&`:
   ```powershell
   & $exe --input $inFile --name "build $env:BUILD_ID"
   ```
   `--%` stops parsing for the rest of the line and only expands `%VAR%` style environment variables. It is documented for native commands on Windows, cannot carry `$variables`, and ends at the pipe or newline. Prefer an argument array (`& $exe @args`) when values are dynamic. For passing awkward quotes, see Gotchas.

7. Check native commands yourself. Native programs do not throw by default. In PowerShell 7, `$?` is `$false` exactly when `$LASTEXITCODE` is non-zero, but `$?` is overwritten by the next statement, so read `$LASTEXITCODE` immediately:
   ```powershell
   & robocopy $src $dst /E
   if ($LASTEXITCODE -ge 8) { throw "robocopy failed: $LASTEXITCODE" }   # 0-7 are success codes
   ```
   In PowerShell 7.4+, `$PSNativeCommandUseErrorActionPreference = $true` makes a non-zero exit raise an error under `Stop`. It is `$false` by default and wrong for programs like robocopy that use non-zero for success.

8. Pass objects, not text. Filter with `Where-Object`, shape with `Select-Object -Property Name, Length`, and serialize last. `ConvertTo-Json` defaults to `-Depth 2` and truncates anything deeper (PowerShell 7.1+ warns; 5.1 does not), so set it: `$obj | ConvertTo-Json -Depth 10 -Compress`. Do not parse `Format-Table` output or `Out-String`.

9. Treat execution policy as a guard rail, not security. Microsoft says it is not a security boundary. On Windows the default is `RemoteSigned` for clients and servers; on other platforms it is `Unrestricted` and not enforced. `-ExecutionPolicy Bypass` on a single process (`pwsh -ExecutionPolicy Bypass -File x.ps1`) is honest for your own unsigned script, and scoped to that session via `$Env:PSExecutionPolicyPreference`. Do not use it to run a script you have not read. For a downloaded file you trust, `Unblock-File` is narrower than changing policy. Group Policy overrides all of it.

10. Lint before shipping. `Install-Module PSScriptAnalyzer -Scope CurrentUser`, then `Invoke-ScriptAnalyzer -Path . -Recurse -Severity Error,Warning,ParseError`. It flags `Invoke-Expression`, plain-text passwords, aliases, and state-changing functions without ShouldProcess. Suppress a rule narrowly with `[Diagnostics.CodeAnalysis.SuppressMessageAttribute('RuleName','',Justification='why')]`.

## Gotchas

- Windows PowerShell 5.1 (`powershell.exe`) vs PowerShell 7 (`pwsh.exe`): 7 has `??`, `?.`, ternary, `ForEach-Object -Parallel`, and `-File` is the default first positional argument. In 7, `$?` also reflects `(...)`, `$(...)` and `@(...)` correctly; in 5.1 they reset it to `$true`.
- Native stderr: in 5.1 under `Stop`, a native program writing to stderr can surface as an error even on success; 7 no longer applies `$ErrorActionPreference` to native stderr and sets `$?` only from the exit code. Test on the version you deploy to.
- Native argument quoting changed in 7.3: `$PSNativeCommandArgumentPassing` is `Windows` by default there (standard quoting, but legacy for `cmd.exe`, `.bat`, `.cmd`, `.vbs` and similar). Scripts that worked around 5.1 quoting can break. Use `Start-Process -ArgumentList` or `--%` when you need exact control, and never pass untrusted text to `.bat`/`cmd.exe`.
- `Set-StrictMode` is scoped: set it in the script, not just your profile. Under strict mode `$Confirm` is not defined by `SupportsShouldProcess`; test `$PSBoundParameters.ContainsKey('Confirm')`.
- `-WhatIf` is not always inherited when a script module calls a function in another script module. Pass `-WhatIf:$WhatIfPreference` explicitly on calls that change state.
- `Write-Error` inside a function sets `$?` to `$false` only for that call, not for the function; use `throw` to stop.
- `exit` in a script sets the process exit code under `pwsh -File`; an uncaught exception gives 1. Make CI check the exit code, not output text.

## Verify

Run on the target PowerShell (Windows, not run here):

```powershell
pwsh -NoProfile -File .\clean.ps1 -Path C:\temp\demo -WhatIf   # prints "What if: ..." lines, deletes nothing
pwsh -NoProfile -File .\clean.ps1 -Path C:\nope; $LASTEXITCODE    # validation error, non-zero exit
Invoke-ScriptAnalyzer -Path .\clean.ps1 -Severity Error,Warning,ParseError   # no findings
```

Confirm the `-WhatIf` run leaves the folder unchanged and the bad-path run fails before touching anything.

## Sources

- https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/set-strictmode
- https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_preference_variables
- https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_try_catch_finally
- https://learn.microsoft.com/en-us/powershell/scripting/learn/deep-dives/everything-about-shouldprocess
- https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_automatic_variables
- https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_parsing
- https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.utility/convertto-json
- https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_execution_policies
- https://learn.microsoft.com/en-us/powershell/scripting/whats-new/differences-from-windows-powershell
- https://learn.microsoft.com/en-us/powershell/utility-modules/psscriptanalyzer/using-scriptanalyzer
