---
name: spotify-mac-remote
description: Import Spotify playlist links and play full songs from another Mac app by remote-controlling Spotify.app with AppleScript (user's own Premium), and stop Spotify stealing focus on track change. Use for "play Spotify songs in my app", "Spotify keeps popping up", or Spotify link import.
---

# Spotify through remote control

Spotify's audio is DRM-protected, so the app asks Spotify.app to play it instead of ripping audio.

## Import a playlist link (no login)
Fetch `https://open.spotify.com/embed/playlist/<id>` and parse the JSON in `<script id="__NEXT_DATA__">`. It lists at most 100 tracks, so return a `truncated` flag and tell the user. Keep each track id (`sid`) for playback.

## Play
Run `osascript -e 'tell application "Spotify" to play track "spotify:track:<id>"'`. Control it with `pause`, `next track`, `player position`, `player state` and `sound volume`. Wrap commands in `if application "Spotify" is running` so they never launch it by accident.

## Keep it from interrupting the user
Spotify activates itself on every track change. After each play or resume:
1. Start it quietly with `open -g -j -a Spotify`; wait ~7 s on a cold start.
2. Read the frontmost app with `lsappinfo front`. When it is Spotify, hide it (`System Events` → `set visible of process "Spotify" to false`), looping while its window appears; fall back to re-activating the previous app.
3. Run this guard for 10 s after a cold start, 2.5 s after play, 1.5 s after resume.

## Gotchas
- The first AppleScript call shows a macOS Automation prompt; explain it in `NSAppleEventsUsageDescription`.
- Pause Spotify on close only if your app started the playback.
- Record and restore Spotify's volume if a test changes it.
- Test plays land in the user's listening history, so see `gentle-app-testing`.

## Related
`mac-web-ui-app` for the host app; `free-music-sources` for music that needs no Spotify.
