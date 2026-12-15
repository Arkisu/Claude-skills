---
name: macos-osascript-automation
description: Control Mac apps from a shell or script with osascript (AppleScript and JavaScript for Automation, JXA). Run one-liners and files, pass arguments, return values, check an app is running first, System Events basics, Automation permission prompt, timeouts, quoting from Python or bash. Use for "script the Mac", "osascript", "tell application".
---

# macOS osascript automation

Drive scriptable Mac apps from the command line with `osascript`, safely and with predictable output.

## Steps

1. Run a one-liner with `-e`. The last `return` value is printed to stdout.
   `osascript -e 'return 1+2'` prints `3`. Several `-e` flags become consecutive lines of one script, which lets you write multi-line blocks without a heredoc.
2. Use JavaScript instead with `-l JavaScript`; the value of the last expression is printed.
   `osascript -l JavaScript -e 'JSON.stringify({a:1})'` prints `{"a":1}`. Return JSON from JXA when a caller will parse it.
3. Run a file and pass arguments after the path. AppleScript needs `on run argv ... end run`; JXA needs `function run(argv){...}`. Arguments arrive as strings, one per item, so spaces survive.
   `osascript t.applescript "a b" c` with `return item 1 of argv` gives `a b`.
   `osascript -l JavaScript t.js x "y z"` with `return argv.join("|")` gives `x|y z`.
   Passing data as arguments avoids building script text out of strings.
4. Check an app is running before talking to it. A bare `tell application "X"` launches X if it is closed.
   `osascript -e 'application "Finder" is running'` prints `true` and does not launch the app. Guard the real call:
   `if application "Foo" is running then tell application "Foo" to ...`
   In JXA use `Application("Foo").running()`.
5. Query other processes through System Events, a windowless background app that macOS starts on demand.
   `osascript -e 'tell application "System Events" to return name of first process whose frontmost is true'` prints the frontmost app name.
   `osascript -e 'tell application "System Events" to count (every process whose background only is false)'` counts visible apps.
6. Run shell commands from a script with `do shell script "..."`. It uses `sh`, not zsh, and returns stdout as text. Escape user text with `quoted form of`:
   `osascript -e 'on run argv' -e 'return quoted form of (item 1 of argv)' -e 'end run' "it's"` prints `'it'\''s'`.
7. Call it from Python without a shell, one list item per argument, so no shell quoting applies:
   `subprocess.run(["osascript","-e","on run argv","-e","return item 1 of argv","-e","end run", text], capture_output=True, text=True)`
   Check `returncode`; read the error text from `stderr`.
8. Choose the output format with `-s`. Plain output shows a list as `1, a`; `-s s` shows source form `{1, "a"}`, which is easier to parse. (`-s` takes `h`, `e`, `s`, `o` flags; see `man osascript`.)
9. Expect a permission prompt the first time a script controls an app. macOS shows "wants access to control X" under Privacy and Security, Automation, per calling app (Terminal, your IDE, a Python host). Pressing Don't Allow gives error -1743; fix it in System Settings, Privacy and Security, Automation. Sending keystrokes or clicking UI through System Events also needs Accessibility. (Prompt behaviour not run here, since it would change the user's permission list.)
10. Bound slow app calls with `with timeout of N seconds ... end timeout` (a slow app otherwise fails with error -1712, "Apple event timed out"). Not run here against a slow app.

## Gotchas

- `tell application "X"` launches X. Test with `is running` first, or the script will open apps the user closed.
- Using an unknown app name fails with `Can't get application "X". (-1728)` and exit code 1. Errors go to stderr, so capture it.
- `error "boom" number 42` prints `execution error: boom (42)` and exits 1. Script errors exit 1 and usage errors exit 2; the Apple error number is in the text.
- `with timeout` covers Apple events sent to apps. A plain `delay 4` inside `with timeout of 2 seconds` does not time out (exit 0). Put a `timeout` command or a Python `timeout=` around the whole `osascript` call to cap everything.
- A `return` ends the script. Later `-e` lines after it never run.
- `do shell script` runs `sh`; `$0` is `sh`, and your zsh aliases and PATH additions are missing. Use full paths.
- `osascript -h` is not valid (usage line plus `illegal option`); read `man osascript`.
- The permission is granted to the app that launched osascript. A script that works in Terminal can fail under cron, launchd or a different IDE until that host is allowed.

## Verify

Run these; none launch or change an app:

```
osascript -e 'return 1+2'                                   # 3
osascript -e 'application "Finder" is running'              # true
osascript -l JavaScript -e 'JSON.stringify({a:1})'          # {"a":1}
osascript -e 'tell application "NoSuchApp" to activate'; echo $?   # -1728 error, 1
```

## Related

- `man osascript` for flags; Apple's "Mac Automation Scripting Guide" and "Release Notes: JavaScript for Automation" for language details.
- Use an app's Script Editor dictionary (File, Open Dictionary) to see which commands it supports.
