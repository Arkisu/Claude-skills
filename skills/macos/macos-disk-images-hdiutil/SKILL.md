---
name: macos-disk-images-hdiutil
description: Create, mount, verify, convert and encrypt .dmg disk images from the macOS terminal with hdiutil, and build a clean distributable app .dmg. Use for "make a dmg", "hdiutil create srcfolder", "mount a dmg without opening Finder", "verify a disk image", "password-protected dmg".
---

# Disk images with hdiutil

Build and inspect .dmg files from the shell without Finder or GUI tools.

## Steps

1. Stage a folder holding exactly what the user should see: the `.app`, a symlink for drag-install (`ln -s /Applications stage/Applications`), and any readme. The image contents mirror this folder.
2. Create a compressed, read-only image:
   `hdiutil create -srcfolder stage -volname "My App" -fs HFS+ -format UDZO -ov MyApp.dmg`
   `-volname` is the name shown when mounted, `-fs HFS+` gives a small, widely compatible image, `UDZO` is zlib-compressed read-only, `-ov` overwrites an existing file.
3. Verify the image: `hdiutil verify MyApp.dmg`. It should end with `checksum of "MyApp.dmg" is VALID`.
4. Inspect it: `hdiutil imageinfo MyApp.dmg` (look at `Format:`, `Encrypted:`, size lines). Add `-plist` for machine-readable output.
5. Mount for inspection without a Finder window or desktop icon:
   `mkdir mnt && hdiutil attach MyApp.dmg -nobrowse -readonly -mountpoint "$PWD/mnt"`
   `-nobrowse` hides it from Finder, `-readonly` prevents changes, and an explicit `-mountpoint` avoids `/Volumes` name clashes and gives a predictable path.
6. Always unmount when done: `hdiutil detach mnt`. If it reports busy, close whatever uses it, then retry (`-force` only as a last resort).
7. Convert between formats with `hdiutil convert in.dmg -format UDRW -o out.dmg`. UDRW is read-write (to edit contents), UDZO is compressed read-only (to ship).
8. Make an empty writable image: `hdiutil create -size 10m -fs APFS -volname Scratch blank.dmg`. Add `-type SPARSE` for a growing image (not run here).
9. Make an encrypted image: `echo "$PW" | hdiutil create -size 5m -fs APFS -encryption AES-256 -stdinpass -volname Sec enc.dmg`. Attach it with `-stdinpass` and pipe the password the same way every time: a password piped with `printf '%s'` did not unlock an image created with `echo` (trailing newline), "Authentication error".
10. To ship an app, build the image from a staged folder (steps 1-2), then sign and notarize the `.dmg` (`codesign`, `xcrun notarytool`, `xcrun stapler`; not run here) before uploading, or Gatekeeper will warn users.

## Gotchas

- Current macOS prints a deprecation warning on nearly every hdiutil verb, pointing at `diskutil image ...`. The commands above still work; the warning goes to stderr, so do not treat it as failure.
- `hdiutil create` without `-ov` fails with "File exists" if the target is there.
- Commands on an encrypted image (`imageinfo`, `attach`) prompt for a password. With no terminal input they print `canceled`. Use `-stdinpass` and pipe the password in; avoid putting it on the command line.
- Mounting without `-mountpoint` places the volume in `/Volumes`; a second image with the same volume name gets a suffix, which breaks scripts that hard-code the path.
- `hdiutil attach` prints the device (`/dev/diskN`) per partition. Detach by mount point or by the whole-disk device, not a partition slice you guessed.
- Staging a folder containing symlinks keeps them as links (the `Applications` shortcut works); do not dereference them.
- Run `hdiutil info` to find images still attached from earlier runs. It lists other images on the machine too, so detach only your own.

## Verify

After step 6, `hdiutil info | grep "$PWD"` prints nothing, `ls mnt` was seen to list the staged files while attached, and `hdiutil verify` reported VALID. For a shipped app, also run `spctl -a -t open --context context:primary-signature MyApp.dmg` (not run here) after signing.

## Related

- `man hdiutil` for the full verb list (`resize`, `compact`, `makehybrid`, `checksum`).
