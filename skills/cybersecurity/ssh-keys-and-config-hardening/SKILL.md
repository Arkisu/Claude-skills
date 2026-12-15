---
name: ssh-keys-and-config-hardening
description: Create strong SSH keys, write a safe ~/.ssh/config, and harden sshd. Use for "generate an ed25519 key", "ssh keeps offering the wrong key", "check my ssh config", "disable password login", "host key changed", or "rotate a leaked SSH key".
---

# SSH keys and config hardening

For developers and sysadmins who secure SSH access to servers and Git hosts: strong keys, a predictable client config, a locked-down server, and a plan for compromise.

## Steps

1. Generate a modern key with a passphrase and extra KDF rounds. Ed25519 is small and fast; `-a 100` makes brute-forcing a stolen key file slower. Use one key per purpose (for example one per Git host, one per server group).
   `ssh-keygen -t ed25519 -a 100 -f ~/.ssh/id_git -C "laptop-git-2026"`
   Leave the passphrase prompt non-empty. To add or change one later: `ssh-keygen -p -a 100 -f ~/.ssh/id_git`.
2. Record the fingerprint so you can compare it with what a server or Git host shows: `ssh-keygen -l -f ~/.ssh/id_git.pub` prints `256 SHA256:... comment (ED25519)`. Add `-E md5` only for old systems that list MD5.
3. Fix permissions. The directory should be `700`, private keys `600`, public keys and `known_hosts` may be `644`: `chmod 700 ~/.ssh && chmod 600 ~/.ssh/id_git`. ssh refuses a private key that others can read.
4. Write `~/.ssh/config` so each host uses only its own key:
   ```
   Host git.example
     HostName git.example.com
     User git
     IdentityFile ~/.ssh/id_git
   Host app-int
     HostName 10.0.0.5
     ProxyJump bastion
   Host bastion
     HostName bastion.example.com
     User ops
   Host *
     IdentitiesOnly yes
     AddKeysToAgent yes
     IgnoreUnknown UseKeychain
     UseKeychain yes
   ```
   `IdentitiesOnly yes` stops ssh from offering every agent key to every server (which leaks key names and trips `MaxAuthTries`). `ProxyJump` reaches internal hosts through a bastion without agent forwarding. `UseKeychain` is macOS-only; `IgnoreUnknown UseKeychain` keeps the same file working on Linux. Put specific `Host` blocks before `Host *`, since the first value found wins.
5. Load the key once. On macOS: `ssh-add --apple-use-keychain ~/.ssh/id_git` stores the passphrase in the Keychain (not run here; it touches the real agent). Elsewhere `ssh-add ~/.ssh/id_git`. List loaded keys with `ssh-add -l`. Avoid `ForwardAgent yes` except for hosts you fully trust; prefer `ProxyJump`.
6. Check what ssh will really do before debugging a login, with no connection made:
   `ssh -G git.example | grep -iE '^(hostname|user|identityfile|identitiesonly|proxyjump) '`
   Add `-F <file>` to test a config file without installing it.
7. Verify host keys the first time you connect. Compare the fingerprint ssh shows with one from the provider's documentation or the server console (`ssh-keygen -l -f /etc/ssh/ssh_host_ed25519_key.pub` on the server). Keep `StrictHostKeyChecking` at its default (`ask`); never set it to `no` globally.
8. Harden the server (server-side, not run here). Keep your current session open and a second session ready, then edit `/etc/ssh/sshd_config` (or a file in `sshd_config.d/`):
   ```
   PasswordAuthentication no
   KbdInteractiveAuthentication no
   PermitRootLogin no
   PubkeyAuthentication yes
   AllowUsers deploy alice
   MaxAuthTries 3
   ```
   Validate and view the effective result with `sudo sshd -T | grep -iE 'passwordauth|permitroot|allowusers|maxauthtries'`, then reload (`systemctl reload sshd`, or `ssh` as the unit name on Debian; not run here). Confirm key login from a new terminal before closing the old one. Install your public key first (`ssh-copy-id -i ~/.ssh/id_git.pub user@host`, not run here).
9. Remove a stale or changed host entry only after confirming the change is legitimate (reinstall, new IP): `ssh-keygen -R git.example.com`. Look one up with `ssh-keygen -F git.example.com -l`.
10. Rotate a compromised key: generate a new key (step 1); add its public key to every server's `authorized_keys` and Git host account; remove the old public key line from each (`ssh-keygen -l -f` on the old `.pub` identifies the line by fingerprint); `ssh-add -d ~/.ssh/old_key` and delete the old files; check server auth logs for logins from unknown addresses; if the old key was used for commit signing, revoke it there too.

## Gotchas

- `ssh -G` prints keys in lowercase and shows `addkeystoagent true`; it does not print `UseKeychain`, so check that one by test login, not by `-G`.
- `UseKeychain` fails with "Bad configuration option" on OpenSSH builds that lack it, unless `IgnoreUnknown UseKeychain` appears first.
- Changing the passphrase with `ssh-keygen -p` rewrites the private key in place; a copy made earlier still has the old passphrase.
- `ssh-keygen -R` and `-F` act on `~/.ssh/known_hosts` by default; `-R` saves the original as `known_hosts.old`. Hashed entries (`HashKnownHosts`) still match by hostname, so use the name you connect with.
- A private key with mode `644` is rejected with "UNPROTECTED PRIVATE KEY FILE"; do not work around it with a looser setting, fix the mode.
- Setting `AllowUsers` locks out everyone not listed, including you if you mistype. Test in a second session.
- Deleting a key from `authorized_keys` does not end sessions already open; kill them.

## Verify

```
ssh-keygen -l -f ~/.ssh/id_git.pub          # shows 256 SHA256:... (ED25519)
ls -l ~/.ssh/id_git                          # -rw-------
ssh -G git.example | grep -i identitiesonly  # identitiesonly yes
```
Server: `sudo sshd -T | grep -i passwordauthentication` shows `no`, and `ssh -o PubkeyAuthentication=no user@host` is refused (not run here).

## Related

Use a separate key per Git host and enable commit signing with `gpg.format ssh` if you want signed commits.
