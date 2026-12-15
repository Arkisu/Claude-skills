---
name: winget-package-management
description: Install, upgrade, pin, export and restore Windows software from the command line with winget. Use for "install X with winget", "set up a new Windows machine", "winget upgrade --all", "export my apps and reinstall", "pin a package version", or a winget script that hangs on prompts.
---

# winget package management

Checked against official docs; not run on Windows in this repo's CI.

For anyone setting up or reproducing a Windows machine's software from a terminal or script. Goal: find the exact package ID, install it silently, keep it updated, and capture the set in a file you can replay.

## Steps

1. Refresh and inspect sources: `winget source update`, then `winget source list`. Default sources are `msstore`, `winget` and `winget-font` (the font source is explicit, so it is only searched with `-s winget-font`). Why: stale source data causes "no package found".
2. Find the ID: `winget search vscode`, then `winget show --id Microsoft.VisualStudioCode --exact`. Search is a case-insensitive substring match with no wildcards; `show` prints the installer type and URL winget would use on this device. Use `--versions` to list available versions.
3. Install deterministically:
   `winget install --id Git.Git --exact --silent --accept-package-agreements --accept-source-agreements`
   `--id --exact` stops a substring query from matching several packages. `--silent` (`-h`) suppresses installer UI. The two accept flags suppress the licence prompts that otherwise block a script. Add `--source winget` if the same ID exists in two sources.
4. Choose scope when the package supports both: `--scope user` (no admin, current account) or `--scope machine` (all users, usually needs elevation). Docs link known scope issues in their troubleshooting page, so check the result with `winget list --scope`. Several IDs can follow one `install` (`winget install A.B C.D`).
5. See what is installed and what is outdated: `winget list` (includes apps not installed by winget), `winget list --id Git.Git --exact`, `winget list --upgrade-available`. `list` and `upgrade` also accept `--scope user|machine` as a filter.
6. Upgrade: `winget upgrade` with no arguments only previews. Then `winget upgrade --all --silent --accept-package-agreements --accept-source-agreements`. Add `--include-unknown` (`-u`) to also try packages whose installed version winget cannot read; those otherwise never upgrade.
7. Hold a package back with a pin: `winget pin add --id Microsoft.PowerToys --exact`. Three behaviours:
   - plain pin: skipped by `upgrade --all`, still upgradable by name or with `--include-pinned`;
   - `--blocking`: no upgrade at all until `winget pin remove --id ...`;
   - `--version 0.70.*`: gate to a version range.
   Inspect with `winget pin list`; `winget pin reset` only shows what would go, `--force` actually clears.
8. Capture the machine: `winget export -o apps.json` (add `--include-versions` to record installed versions; without it import takes latest). Edit out unwanted entries, commit the file. Packages winget cannot match to a source are warned about and left out.
9. Rebuild elsewhere: `winget import -i apps.json --accept-package-agreements --accept-source-agreements`. Add `--ignore-unavailable` so one missing package does not abort the run, `--ignore-versions` to take latest, `--no-upgrade` to skip packages already present.

## Script pattern

```powershell
$flags = '--silent','--accept-package-agreements','--accept-source-agreements','--disable-interactivity'
winget install --id Git.Git --exact @flags
$rc = $LASTEXITCODE
if ($rc -notin 0, -1978335135) { throw "winget failed: $rc" }   # 0 ok, 0x8A150061 already installed
```

Check `$LASTEXITCODE` per command; winget does not throw. Codes (hex, from the winget-cli return-code table; PowerShell prints them as signed 32-bit ints):

| Meaning | Hex | Signed |
|---|---|---|
| Already installed | 0x8A150061 | -1978335135 |
| No applicable upgrade | 0x8A15002B | -1978335189 |
| No applicable installer | 0x8A150010 | |
| No packages found | 0x8A150014 | |
| Multiple packages found | 0x8A150016 | |
| Package agreements not accepted | 0x8A150041 | |
| Source agreements not accepted | 0x8A150046 | |
| Installer hash mismatch | 0x8A150011 | |
| Reboot needed to finish | 0x8A150109 | -1978334967 |

## Gotchas

- `--silent` is `-h` in winget, not help (`-?` is help).
- Without both accept flags a fresh machine stops at the source-agreement prompt, even for `search` and `list`. Add `--accept-source-agreements` to those too in scripts.
- A "no applicable upgrade" code on `upgrade <id>` means up to date, not failure; treat it as success in scripts.
- `upgrade --all` silently skips pinned packages and unknown-version packages; a package that never updates usually has one of those two causes. Check `winget pin list` and `winget list --include-unknown`.
- Blocking and gating pins also stop `upgrade <id>`; `--force` overrides them.
- `--accept-package-agreements` covers the package licence only, not extra offers inside an installer; pair it with `--silent`.
- `source add`, `remove` and `reset` need an elevated prompt. Installing from a local `--manifest` is disabled until an admin runs `winget settings --enable LocalManifestFiles`.
- `--ignore-security-hash` and `--force` weaken safety checks; do not put them in shared scripts.
- msstore packages use opaque IDs (for example `XP9KHM4BK9FZ7Q`) and are installed with `-s msstore`.
- A pin or an exported `Version` can pin you to an installer that is later removed from the repository; import then fails unless `--ignore-versions` or `--ignore-unavailable` is set.
- Logs are in `%LOCALAPPDATA%\Packages\Microsoft.DesktopAppInstaller_8wekyb3d8bbwe\LocalState\DiagOutputDir`; add `--verbose-logs` when diagnosing.

## Versus Chocolatey and Scoop

Chocolatey has the larger legacy catalogue and often needs an elevated shell; Scoop installs portable apps per user without admin and uses "buckets" as sources. winget installs the vendor's own installer from a Microsoft-run catalogue and needs no third-party bootstrap; pick another manager only for a package winget lacks. (Chocolatey and Scoop points are general knowledge, not from the winget docs.)

## Verify

After an install, run `winget list --id Git.Git --exact` and check the version column and a zero exit code (`echo $LASTEXITCODE`). After an import, run `winget export -o check.json` and compare package IDs with `apps.json`. Before an unattended upgrade, run `winget upgrade` and read the list it would change.

## Related

- `winget configure` (DSC-style machine configuration) goes beyond package lists; see the Learn docs.

## Sources

- https://learn.microsoft.com/en-us/windows/package-manager/winget/install
- https://learn.microsoft.com/en-us/windows/package-manager/winget/search
- https://learn.microsoft.com/en-us/windows/package-manager/winget/show
- https://learn.microsoft.com/en-us/windows/package-manager/winget/list
- https://learn.microsoft.com/en-us/windows/package-manager/winget/upgrade
- https://learn.microsoft.com/en-us/windows/package-manager/winget/pinning
- https://learn.microsoft.com/en-us/windows/package-manager/winget/export
- https://learn.microsoft.com/en-us/windows/package-manager/winget/import
- https://learn.microsoft.com/en-us/windows/package-manager/winget/source
- https://github.com/microsoft/winget-cli/blob/master/doc/windows/package-manager/winget/returnCodes.md
