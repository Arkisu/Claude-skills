---
name: macos-defaults-settings
description: Read, change, back up and undo Mac preferences from the terminal with `defaults`, plutil and PlistBuddy. Use for "change a hidden macOS setting", "defaults write", "read an app's preferences", "reset an app's settings", "why didn't my defaults change apply", "export or convert a plist".
---

# macOS defaults and plist settings

Inspect and edit preferences safely: look first, back up, write with the right type, and know how to undo.

## Steps

1. Find the domain. `defaults domains | tr ',' '\n' | grep -i <app>` lists domains. Use the bundle id (`com.vendor.App`), `-g` (same as `NSGlobalDomain`) for system-wide keys, or a plist file path without `.plist`. `defaults find <text>` searches all domains for a key or value (slow, noisy).
2. Read before writing. `defaults read <domain>` dumps everything, `defaults read <domain> <key>` one key, `defaults read-type <domain> <key>` prints its type. A missing key or domain exits 1 with an error, so test with `$?`. A key that is absent means the app uses its built-in default.
3. Back up the domain. `defaults export <domain> ~/backup-<domain>.plist` writes a real plist file. Do this before every change; it is your undo.
4. Write with an explicit type, or `defaults` guesses (and stores a string where an app wants a number):
   - `defaults write <domain> <key> -bool true`, `-int 3`, `-float 1.5`, `-string "text"`
   - `-date "2026-01-01 00:00:00 +0000"`
   - `-array a b c` (replaces the whole array; `-array-add x` appends)
   - `-dict k v n -int 1` (`-dict-add k v` adds to an existing dict)
5. Per-machine keys use `-currentHost`: `defaults -currentHost write <domain> <key> ...`. It must come right after `defaults`. These live in `~/Library/Preferences/ByHost/<domain>.<hardware-uuid>.plist`.
6. Make it take effect. Quit and reopen the app (a running app rewrites its own prefs on quit and can overwrite your change). Apps like Dock or Finder need their process restarted, e.g. `killall Dock` (the system relaunches it; not run here). The preferences daemon caches values, so editing the plist file by hand may not be seen until `killall cfprefsd` (not run here). Prefer `defaults write` over editing files, since it goes through that daemon.
7. Undo.
   - One key: `defaults delete <domain> <key>` (the app falls back to its default).
   - Whole domain: `defaults delete <domain>`.
   - Restore the backup: `defaults import <domain> ~/backup-<domain>.plist`. Import merges: keys added after the backup stay. For a true restore run `defaults delete <domain>` first, then import.
8. Inspect or edit plist files directly:
   - `plutil -p file.plist` pretty-prints; `plutil -lint file.plist` validates.
   - `plutil -convert xml1 -o out.plist in.plist` (or `binary1`) converts format; `plutil -convert json -o - in.plist` prints JSON.
   - `plutil -extract <keypath> raw file.plist` prints one value.
   - `/usr/libexec/PlistBuddy -c "Print :dict:k" f.plist`, `-c "Set :count 42"`, `-c "Add :new string x"`, `-c "Delete :new"`. Key paths use `:` and array indexes like `:list:0`. PlistBuddy edits the file in place, with no backup and no cfprefsd involvement.

## Gotchas

- `defaults read` shows booleans as 1/0 and floats as quoted strings (`"1.5"`); use `read-type` to see the real type.
- `defaults write` to a key with the wrong type may silently break the app's behaviour. Match the type shown by `read-type` on the existing value.
- `defaults delete <domain>` on a missing domain errors with "Domain not found", and deleting a domain can leave a `~/Library/Preferences/<domain>.plist` file behind. Harmless; remove it for a clean slate.
- Sandboxed or App Store apps keep prefs in `~/Library/Containers/<bundle-id>/Data/Library/Preferences/`. Plain `defaults read <bundle-id>` may show nothing; pass that file's path (without `.plist`) instead (not run here).
- `plutil -convert json` fails with "Invalid object in plist for JSON format" if the plist has dates or data values; JSON cannot represent them.
- PlistBuddy `Add` on an existing key fails (exit 1); use `Set`.
- `defaults import` and `export` take one domain; `-g` works too, but back up and test on a throwaway domain like `com.example.test` first.
- Settings under System Settings may be managed by MDM or protected, and changes can be ignored or reset by macOS updates. Hidden keys found online may no longer exist; check with `defaults read` afterwards.

## Verify

Run `defaults read <domain> <key>` and `defaults read-type <domain> <key>`; the value and type must match what you wrote. Then restart the app and confirm the behaviour. To check the undo path: `defaults export` before, change, `defaults delete <domain>` then `defaults import` after, and `defaults read` again should show the original values.

## Related

`man defaults`, `man plutil`, `man PlistBuddy`.
