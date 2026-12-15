---
name: mac-web-ui-app
description: Build a local Mac desktop app (music player, tool, dashboard) as a Python stdlib server plus HTML/JS UI in a pywebview window, packaged as a double-clickable .app. Use for "make me a GUI app", offline or locally hosted apps, Spotify-like players, or skinnable and retro-themed UIs.
---

# Local Mac app: stdlib server + pywebview

## Bundle layout
`Name.app/Contents/{Info.plist, MacOS/Name, Resources/}`
- `MacOS/Name`: shell script that runs `Resources/venv/bin/python -B Resources/gui.py >> "${TMPDIR}/name.log" 2>&1`. `-B` avoids stale bytecode; the log shows startup errors.
- `Info.plist`: `CFBundleIconFile` (icon.icns), plus `NSAppleEventsUsageDescription` when using AppleScript.
- `Resources/venv`: pywebview (WebKit), and mutagen for audio tags.

## Server (`ThreadingHTTPServer`, 127.0.0.1)
- Use a fixed port: localStorage is per origin, so a random port loses every setting.
- Check the `Host` header (DNS rebinding) and require a custom header on each POST.
- Serve static files from an explicit whitelist, so a new file must be added to it or it returns 404. Support `Range` for audio.
- Scan the library with mutagen; fall back to "Artist - Title" file names; ignore folders like `Downloaded` when guessing artist or album.
- Poll a cheap library signature (`/api/changed`) every ~15 s, and skip when `document.hidden`.

## UI
- Skins are CSS variables on `<html data-skin="...">`, with original names and art only (no Microsoft, Apple, Riff or Sonora assets or code; Riff is AGPL, Sonora has no licence).
- Offer layout choices (sidebar left/right/hidden, player top/bottom), image or gradient backgrounds, EQ and visualizer through a lazy `createMediaElementSource`.
- Custom CSS box: strip `url()` and `@import` before applying.
- Native bridge via `js_api`: folder picker, add songs, drag-and-drop.

## Gotchas
- Copy `server.py` to a numbered backup before every patch; a bad patch once broke it.
- Code from a small local model (Qwen) had wrong parsers; read and run it before keeping it.
- Hidden or headless WebKit reports `document.hidden`, which pauses timers. That is not a bug.

## Related
`free-music-sources` (internet catalogs), `spotify-mac-remote` (Spotify playback), `gentle-app-testing` (testing without interrupting the user).
