---
name: macos-spotlight-search
description: Find files fast from the macOS terminal with mdfind and mdls (Spotlight index). Name vs content vs metadata queries, kind and date filters, -onlyin, -0 with xargs, reading file metadata, mdutil -s status, stale index, external drives. Use for "find files on my Mac", "search file contents", "mdfind not working".
---

# macOS Spotlight search from the terminal

Query the Spotlight index with `mdfind` (instant, unlike `find` or `grep -r`) and inspect metadata with `mdls`.

## Steps

1. Check the index is on for the volume you care about: `mdutil -s /` (read-only). Expect "Indexing enabled." Run it on a volume root, not a subfolder.
2. Search by file name: `mdfind -onlyin ~/Projects -name zebra`. `-name` is a case-insensitive substring match on the file name only.
3. Search by content and name together: `mdfind -onlyin ~/Projects zebrafinch`. A bare word matches text inside files and metadata. Add `-count` to just print how many hits.
4. Search by metadata with a query expression (quote it, single quotes so `$time` is not expanded by the shell):
   - Kind: `mdfind -onlyin ~/Projects 'kMDItemKind == "Markdown*"'` (wildcards allowed, but kind strings are localized display names). Language-proof version: `'kMDItemContentTypeTree == "public.plain-text"'`.
   - Date: `mdfind -onlyin ~/Projects 'kMDItemContentModificationDate >= $time.today'`.
   - Name with modifiers: `'kMDItemFSName == "*.txt"c'`. `c` ignores case, `d` ignores diacritics.
   - Content only: `'kMDItemTextContent == "zebrafinch*"cd'`.
   - Combine with `&&` and `||`.
5. Pass results to other commands safely: `mdfind -onlyin ~/Projects -0 -name txt | xargs -0 ls -l`. `-0` separates paths with NUL so spaces in names do not break the pipe.
6. Read what Spotlight knows about one file: `mdls file.txt` for everything, `mdls -name kMDItemKind -name kMDItemFSSize file.txt` for chosen attributes, `mdls -raw -name kMDItemKind file.txt` for a bare value (no `name =` prefix, and no trailing newline) for scripts. A just-created or unindexed file shows `(null)`.
7. Discover attribute names to query: run `mdls` on a similar file and copy the `kMDItem...` key.

## Gotchas

- Silence the noise: `mdfind` prints `[UserQueryParser] Loading keywords...` lines to stderr on some runs. Append `2>/dev/null` in scripts.
- Empty results with no error usually mean the folder is not indexed. Folders under `/tmp` and `/private/tmp` returned nothing in testing, while the same files under `~` were found within seconds. `mdls` still works there because it reads the file directly.
- `mdutil -s <subfolder>` prints "Error: unknown indexing state." That is not a fault; only volumes carry an index status. Use the volume root.
- External drives can show "Indexing disabled." (seen on a mounted disk image). Until indexing is enabled there, `mdfind -onlyin /Volumes/Name` finds nothing; use `find` instead.
- Folders the user lists under Spotlight Privacy in System Settings are excluded (not run here), as are many system paths. If a file you know exists is missing, check there first.
- A just-created file may take several seconds to appear. A stale index (renamed or deleted files still listed) is fixed by Spotlight itself, or by rebuilding with `sudo mdutil -E <volume>` (not run here; it re-indexes the whole volume, so only suggest it to the user, never run it unasked).
- Dates in `mdls` output are UTC; the "today" filter uses local time, so values can look hours off.
- `-onlyin` limits to a directory tree; without it the whole index is searched and results include apps, mail and system files.
- Content search only covers file types that have a Spotlight importer (text, PDF, Office, etc.), not arbitrary binaries.

## Verify

Make a throwaway folder under `~` (not `/tmp`), add two text files containing a unique word, wait about 20 seconds, then `mdfind -onlyin <folder> -count thatword` should print 2. Delete the folder afterwards.

## Related

Use `find` or `grep -r` when the folder is unindexed or you need regexes; `mdfind` cannot do regex.
