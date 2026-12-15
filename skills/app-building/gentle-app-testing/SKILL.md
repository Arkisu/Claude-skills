---
name: gentle-app-testing
description: Test a desktop app's web UI and server without interrupting the user: muted headless Chrome, a report endpoint, no relaunching their apps, no driving their Spotify. Use when a user says an app pops up or interrupts them, or before testing anything that plays audio or opens windows on their Mac.
---

# Test without interrupting the user

The user's screen, audio and accounts are theirs. Test against a copy, in the background.

1. **Isolate**: run a second server on another port with a temp data dir, and drive the UI in headless Chrome: `--headless=new --mute-audio --remote-debugging-port=<p>`. Leave the real app, its window and Spotify alone; test plays end up in their listening history.
2. **Collect results through a `/report` endpoint**: the page POSTs its results and you poll for them. `--dump-dom` runs before async tests finish and gives false failures.
3. **Check offline behaviour** by breaking the relay URL or forcing `navigator.onLine=false`, then confirm the saved local copy plays and skipping raises one toast.
4. **Run long jobs** (90 s+ downloads) as background jobs and poll; a foreground wait looks like a hang.
5. **Back up before patching** (`backup1..n`) and restore if a patch breaks the server.
6. **Report the gaps**: say what ran only in Chrome (not the real WebKit window) and what was never run (Spotify). Ask the user to restart the app themselves.

## Gotcha
Headless pages report `document.hidden`, which pauses visibility-gated timers. Expect that and test those paths by hand-calling the function.

## Related
`mac-web-ui-app`, `spotify-mac-remote`, `free-music-sources`.
