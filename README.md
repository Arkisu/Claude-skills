# Claude-skills

Concise skills for Claude Code, grouped by what you are trying to do.

**How much was verified.** Commands were run on a Mac where possible; anything not run is marked "(not run here)". The Linux and Windows skills could not be run at all: they were checked against official documentation only, say so at the top, and list their sources. Every category except app-building was checked by a second model.

## Software engineering

Change code safely and ship it: refactor, upgrade, release, script safely, find slow or flaky things.

| Skill | What it does |
|---|---|
| [conventional-commits-and-releases](skills/software-engineering/conventional-commits-and-releases) | Write Conventional Commits, pick the next semver bump, generate a changelog from git log with plain git, and cut annotated release tags |
| [dependency-upgrade-playbook](skills/software-engineering/dependency-upgrade-playbook) | Upgrade outdated Python (pip) or Node (npm) dependencies without breaking the app: list what is outdated, read changelogs, upgrade one at a time, keep the lockfile honest, run tests, git-bisect a bad bump, roll back |
| [flaky-test-diagnosis](skills/software-engineering/flaky-test-diagnosis) | Diagnose and fix flaky tests that pass sometimes and fail sometimes |
| [profile-before-optimizing](skills/software-engineering/profile-before-optimizing) | Find why code is slow by measuring, not guessing |
| [refactor-with-characterization-tests](skills/software-engineering/refactor-with-characterization-tests) | Pin legacy or untested code with characterization (golden-master) tests before refactoring it |
| [shell-script-safety](skills/software-engineering/shell-script-safety) | Write bash/sh scripts that fail loudly and run safely unattended: set -euo pipefail and where it silently does nothing, quoting, rm -rf guards, mktemp plus trap cleanup, [[ vs [, safe line reading, find -print0, macOS bash 3.2 vs GNU portability, shellcheck SC2086/SC2155/SC2164 |

## Backend development

Build and debug services: rate limits, retries, caching, queues, HTTP debugging.

| Skill | What it does |
|---|---|
| [api-rate-limiting](skills/backend/api-rate-limiting) | Design and implement API rate limiting that holds up under abuse and overload |
| [background-job-reliability](skills/backend/background-job-reliability) | Make background jobs and queue workers reliable - idempotent handlers, leases and heartbeats, retries with backoff, dead-letter tables, poison messages, outbox pattern, graceful shutdown, queue depth/age metrics |
| [curl-api-debugging](skills/backend/curl-api-debugging) | Use curl to see exactly what an HTTP API call sends and receives |
| [http-and-app-caching](skills/backend/http-and-app-caching) | Make an API faster with HTTP caching headers (Cache-Control, ETag/304, Vary, s-maxage, stale-while-revalidate) and an app-level TTL cache with stampede protection |
| [retries-backoff-idempotency](skills/backend/retries-backoff-idempotency) | Make HTTP retries safe |

## Cybersecurity (defensive)

Secure what you own: certificates, headers, SSH, logins, leaked secrets.

| Skill | What it does |
|---|---|
| [http-security-headers-audit](skills/cybersecurity/http-security-headers-audit) | Audit and set HTTP security response headers on a web app you own: CSP (report-only first), HSTS and preload risks, nosniff, Referrer-Policy, Permissions-Policy, frame-ancestors vs X-Frame-Options, cookie flags, CORS reflected Origin |
| [leaked-secret-response](skills/cybersecurity/leaked-secret-response) | Respond to an API key, token or password committed or pushed to git |
| [password-and-session-security](skills/cybersecurity/password-and-session-security) | Implement login safely - slow salted password hashing (scrypt, argon2, bcrypt), constant-time compare, rehash on login, reset tokens, session ids vs JWT pitfalls, cookie flags, rate limiting |
| [ssh-keys-and-config-hardening](skills/cybersecurity/ssh-keys-and-config-hardening) | Create strong SSH keys, write a safe ~/.ssh/config, and harden sshd |
| [tls-certificate-inspection](skills/cybersecurity/tls-certificate-inspection) | Inspect a TLS certificate and chain with openssl and curl to debug HTTPS errors on servers you own |

## Linux administration

Run and debug a Linux server: services, logs, disks, networking, permissions. Checked against official docs, not run on Linux.

| Skill | What it does |
|---|---|
| [journalctl-troubleshooting](skills/linux/journalctl-troubleshooting) | Read systemd logs fast when a Linux service failed or a box misbehaves |
| [linux-disk-and-process-triage](skills/linux/linux-disk-and-process-triage) | Triage a Linux machine that is out of disk space or running slow |
| [linux-network-port-triage](skills/linux/linux-network-port-triage) | Diagnose "why can't I reach this service" on Linux, read-only |
| [linux-permissions-and-sudo](skills/linux/linux-permissions-and-sudo) | Diagnose Linux 'permission denied' and give services least privilege |
| [systemd-service-and-timer](skills/linux/systemd-service-and-timer) | Write a systemd service unit and timer so a script or app runs on boot, restarts on failure, or runs on a schedule |

## Windows and PowerShell

Script and debug Windows: scheduled tasks, packages, event logs, networking. Checked against Microsoft Learn, not run on Windows.

| Skill | What it does |
|---|---|
| [powershell-safe-scripting](skills/windows/powershell-safe-scripting) | Write PowerShell scripts that fail loudly and can be dry-run |
| [windows-event-log-troubleshooting](skills/windows/windows-event-log-troubleshooting) | Diagnose a Windows crash, failed service or unexpected reboot from the event logs with Get-WinEvent FilterHashtable, wevtutil, Get-Service and sc.exe |
| [windows-network-port-triage](skills/windows/windows-network-port-triage) | Diagnose "why can't I reach this service" on Windows, in order - is anything listening, is it reachable, does the firewall block it, does DNS resolve, is the route right, is the port reserved |
| [windows-task-scheduler](skills/windows/windows-task-scheduler) | Run a script on a schedule or at logon on Windows with schtasks or the ScheduledTasks PowerShell cmdlets |
| [winget-package-management](skills/windows/winget-package-management) | Install, upgrade, pin, export and restore Windows software from the command line with winget |

## macOS command line

Script, search, sign, schedule and configure a Mac from the terminal.

| Skill | What it does |
|---|---|
| [macos-defaults-settings](skills/macos/macos-defaults-settings) | Read, change, back up and undo Mac preferences from the terminal with `defaults`, plutil and PlistBuddy |
| [macos-disk-images-hdiutil](skills/macos/macos-disk-images-hdiutil) | Create, mount, verify, convert and encrypt .dmg disk images from the macOS terminal with hdiutil, and build a clean distributable app .dmg |
| [macos-keep-awake-power](skills/macos/macos-keep-awake-power) | Keep a Mac awake for a long job with caffeinate, or find out why it will not sleep (or sleeps too soon) using pmset assertions and logs |
| [macos-launchagent-scheduler](skills/macos/macos-launchagent-scheduler) | Run a script on a schedule, at login, or kept alive on a Mac with a per-user LaunchAgent (launchd plist) |
| [macos-osascript-automation](skills/macos/macos-osascript-automation) | Control Mac apps from a shell or script with osascript (AppleScript and JavaScript for Automation, JXA) |
| [macos-sign-and-notarize](skills/macos/macos-sign-and-notarize) | Sign, notarize and staple a Mac .app or script bundle so others open it without Gatekeeper warnings |
| [macos-spotlight-search](skills/macos/macos-spotlight-search) | Find files fast from the macOS terminal with mdfind and mdls (Spotlight index) |

## Git

Find which change broke things.

| Skill | What it does |
|---|---|
| [git-bisect-find-bug](skills/git/git-bisect-find-bug) | Find the commit that introduced a bug or broke a test or build using git bisect, by hand or automated with `git bisect run` |

## Building local apps

Make a desktop music player or tool and test it without disturbing the user.

| Skill | What it does |
|---|---|
| [free-music-sources](skills/app-building/free-music-sources) | Add internet music (search, stream, save offline) to a player app from legal free catalogs: Audius, Internet Archive netlabels and Radio Browser |
| [gentle-app-testing](skills/app-building/gentle-app-testing) | Test a desktop app's web UI and server without interrupting the user: muted headless Chrome, a report endpoint, no relaunching their apps, no driving their Spotify |
| [mac-web-ui-app](skills/app-building/mac-web-ui-app) | Build a local Mac desktop app (music player, tool, dashboard) as a Python stdlib server plus HTML/JS UI in a pywebview window, packaged as a double-clickable .app |
| [spotify-mac-remote](skills/app-building/spotify-mac-remote) | Import Spotify playlist links and play full songs from another Mac app by remote-controlling Spotify.app with AppleScript (user's own Premium), and stop Spotify stealing focus on track change |

## Install

Install one category as a plugin (38 skills across 8 plugins):

```
/plugin marketplace add Arkisu/Claude-skills
/plugin install backend@arkisu-skills
```

Replace `backend` with another category name from the headings above (`software-engineering`, `cybersecurity`, `linux`, `windows`, `macos`, `git`, `app-building`). The plugin install is untested. Or copy any folder from `skills/<category>/` into `~/.claude/skills/`. Install only what you use: each installed skill adds its description to every session.

Security skills are defensive: test only systems you own.

`python3 lint.py` checks every skill; `python3 build_marketplace.py` regenerates the marketplace file. MIT licensed.
