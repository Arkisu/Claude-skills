---
name: macos-sign-and-notarize
description: Sign, notarize and staple a Mac .app or script bundle so others open it without Gatekeeper warnings. Use for "app is damaged", "cannot be opened because the developer cannot be verified", codesign, Developer ID, notarytool, stapler, spctl, hardened runtime, or sharing a Mac app without a paid Apple account.
---

# macOS sign and notarize

Get a .app that other people's Macs open cleanly: sign, notarize, staple, then test as a downloader would.

## Steps

1. Pick the tier. Ad-hoc signing (`--sign -`) is free, but other Macs still warn. Only a Developer ID certificate (paid Apple Developer Program) plus notarization opens with no warning. Check what you hold: `security find-identity -v -p codesigning` (look for "Developer ID Application"; an "Apple Development" identity is valid but cannot notarize).
2. Sign. Ad-hoc: `codesign --force --deep --sign - App.app`. Developer ID: `codesign --force --deep --options runtime --timestamp --sign "Developer ID Application: Name (TEAMID)" App.app`. Hardened runtime (`--options runtime`) and a secure timestamp are required for notarization. `--deep` is fine for simple bundles; for bundles with nested helpers, sign inner code first, the .app last.
3. Add entitlements only if the hardened runtime blocks something your code needs (JIT, unsigned libraries, mic): `codesign --force --options runtime --entitlements e.plist --sign ... App.app`. Start with none and add keys only when the app fails.
4. Verify the signature: `codesign --verify --deep --strict --verbose=2 App.app` (silent success or "valid on disk"; exit 0). Inspect with `codesign -dv App.app`: ad-hoc shows `Signature=adhoc`, `TeamIdentifier=not set`; with the runtime on, `flags=0x10002(adhoc,runtime)`.
5. Zip for upload, keeping the bundle intact: `ditto -c -k --keepParent App.app App.zip`. Plain `zip` can drop attributes and break the signature.
6. One-time credentials (not run here): `xcrun notarytool store-credentials "notary" --apple-id you@example.com --team-id TEAMID` (prompts for an app-specific password and saves it in the keychain). Then the name `notary` is your keychain profile.
7. Submit and wait (not run here): `xcrun notarytool submit App.zip --keychain-profile "notary" --wait`. Expect `status: Accepted`. If Invalid, get the reason: `xcrun notarytool log <submission-id> log.json --keychain-profile "notary"`.
8. Staple the ticket (not run here): `xcrun stapler staple App.app`, then `xcrun stapler validate App.app`. Stapling lets Gatekeeper pass offline. A .zip cannot be stapled, so staple the .app and re-zip it, or ship a .dmg, which must itself be signed and notarized before you staple it.
9. Assess like Gatekeeper: `spctl --assess --type execute -vv App.app`. Ad-hoc prints `rejected` (run here); a notarized app should print `accepted` with `source=Notarized Developer ID` (not run here).
10. For your own testing, strip the quarantine flag so a downloaded copy of your build launches: `xattr -dr com.apple.quarantine App.app`. Do not tell users to do this to get around your own warnings; sign and notarize instead.
11. No paid account: ship the ad-hoc signed app. Users try to open it once, dismiss the warning, then go to System Settings > Privacy & Security, click Open Anyway (it appears only for a short time after the blocked launch) and confirm (first launch only). Since macOS 15 (Sequoia), Control-click > Open no longer overrides Gatekeeper, so do not give that advice. Zipped downloads are quarantined, so every user does this once.

## Gotchas

- An ad-hoc signed app fails `spctl --assess` with `rejected` (exit 3). That is expected, not a broken signature; `codesign --verify` still passes.
- Re-signing says `replacing existing signature`; `--force` is needed or codesign refuses to overwrite.
- Entitlements attach to Mach-O binaries. With a shell-script main executable, `codesign -d --entitlements - App.app` printed nothing here. For hardened-runtime needs, make the launcher a small compiled binary that execs your script.
- Editing any file inside the bundle after signing invalidates the seal. Sign last, after the final copy or build step.
- `xattr -dr` removes the quarantine flag, so the test no longer matches a real download. To simulate one, set it: `xattr -w com.apple.quarantine "0081;00000000;Safari;" App.app`.
- `altool` is the old notary tool; use `notarytool` (ships with the Xcode command line tools).
- Never put the app-specific password in scripts or git; the keychain profile exists to avoid that.

## Verify

Run, in a scratch folder with a throwaway .app: sign, then `codesign --verify --deep --strict App.app; echo $?` prints 0. Then `xattr -w com.apple.quarantine "0081;00000000;Safari;" App.app`, `xattr -dr com.apple.quarantine App.app`, `xattr -l App.app` prints nothing. For a real release, `spctl --assess --type execute -vv App.app` must say `accepted` and `stapler validate` must say the action worked.

## Related

- `mac-web-ui-app` skill for building the .app bundle that this skill signs.
