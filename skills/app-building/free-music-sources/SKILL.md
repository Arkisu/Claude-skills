---
name: free-music-sources
description: Add internet music (search, stream, save offline) to a player app from legal free catalogs: Audius, Internet Archive netlabels and Radio Browser. Use when asked to make a music app use the internet as a source, be independent of Spotify, stream or download songs, or when yt-dlp or ripping Spotify/YouTube comes to mind.
---

# Free music sources

Stream and optionally keep music without any account, using catalogs that allow it.

## Why not yt-dlp
Riff-style apps pull YouTube/SoundCloud audio, which takes music without the rights holder's permission. Big services license catalogs and ship DRM streams, which a personal app cannot copy. Build on the three sources below and tell the user why.

## Sources (no key; send a generic User-Agent like `MyApp/1.0`, no personal details)
| Source | Search | Stream | Keep offline when |
|---|---|---|---|
| Audius | `https://api.audius.co/v1/tracks/search?query=Q&app_name=MyApp` | `/v1/tracks/{id}/stream` (302) | `is_downloadable` and not `is_download_gated` |
| Internet Archive | `https://archive.org/advancedsearch.php` with `mediatype:audio AND collection:netlabels AND licenseurl:*creativecommons*`; files from `https://archive.org/metadata/{id}` | `https://archive.org/download/{id}/{file}` | `licenseurl` matches `creativecommons.org/(licenses\|publicdomain)/` |
| Radio Browser | `https://all.api.radio-browser.info/json/stations/search?name=Q` | `url_resolved` | never (live) |

## Build steps
1. **Relay** every stream through your own server (`/net/<kind>/<id>`). Web Audio (EQ, visualizer) outputs silence for cross-origin audio, and the relay also hides the source hosts. Forward `Range` so seeking works.
2. **Guard the relay against SSRF**: https only, allowed hosts only, resolve the host and refuse non-global IPs, repeat the check on every redirect.
3. **Save in the background**: POST with a custom header (`X-App: 1`) and a Host check, answer 202, download to `<name>.part` in a thread (cap 300 MB), rename when done, write tags with mutagen, and let the UI poll a job-state endpoint. Archive downloads take 90-130 s, so a blocking request reads as a failure.
4. **Handle offline**: prefer a saved local copy of a web track; with no copy and no network, skip with one toast. Label radio "Live" and unsaved items "Needs internet".
5. Give web tracks a stable id (`web:<key>`) so queue, favorites and playlists survive a reload.
6. Take lyrics only from the user's own `.lrc` or tags.

## Gotchas
- Audius is user uploads, with many remixes and reuploads of label songs. Do not auto-fill imported Spotify playlists from it.
- Archive search without the licence clause returns items you may not keep.

## Verify
curl each API first (200, and `206 audio/*` with a Range header). Then test the refusals: non-downloadable save, missing header (403), bad Host (403), `127.0.0.1`, `192.168.x.x` and `file://` URLs.

## Related
`gentle-app-testing` for running these checks without disturbing the user; `mac-web-ui-app` for the server this plugs into.
