---
name: tls-certificate-inspection
description: Inspect a TLS certificate and chain with openssl and curl to debug HTTPS errors on servers you own. Use for "certificate has expired", "unable to get local issuer certificate", "hostname mismatch", "missing intermediate", checking cert expiry (-checkend), SNI problems, or TLS version tests.
---

# TLS certificate inspection

For a developer or sysadmin whose HTTPS endpoint fails (curl error 60, browser warning, expiring cert) and who needs to see exactly what the server presents and why verification fails. Only run this against hosts you own.

Every example below was run against a throwaway CA and server cert served by `openssl s_server` on `127.0.0.1:18443`. Substitute your own `host:port` and CA file. `$O` is a modern OpenSSL (see Gotchas for macOS).

## Steps

1. Fetch what the server presents. Always pass `-servername`, because without SNI a multi-site server may return a default cert. `</dev/null` closes stdin so the command exits.
   `openssl s_client -connect HOST:443 -servername HOST -showcerts </dev/null`
   Read the `Certificate chain` block: each `i:` (issuer) must equal the `s:` (subject) of the next entry, and the last issuer must be a root your clients trust. Then read `Verification:` / `Verify return code` at the end.
2. Test verification against a specific trust store with `-CAfile ca.pem` (add `-verify_hostname HOST` for the name check on OpenSSL 3+). Without `-CAfile` a private CA fails with `21 (unable to verify the first certificate)` when the server sends the leaf alone, but `20 (unable to get local issuer certificate)` when it serves the full chain; with the right `-CAfile` and a full chain you get `Verification: OK`. A wrong name gives `62:hostname mismatch`.
3. Pull the key facts from the live cert:
   `openssl s_client -connect HOST:443 -servername HOST </dev/null 2>/dev/null | openssl x509 -noout -dates -subject -issuer -ext subjectAltName -fingerprint -sha256`
   Browsers match the name against the SAN list, not the CN, so check `subjectAltName` first.
4. Check expiry in a script: `openssl x509 -in cert.pem -noout -checkend 2592000`. Exit 0 and "Certificate will not expire" means still valid 30 days (the argument is seconds) from now; exit 1 and "Certificate will expire" means renew. Pipe the s_client output from step 3 into it for a live check.
5. Verify a cert file offline: `openssl verify -CAfile ca.pem cert.pem`. If an intermediate is needed, add `-untrusted intermediate.pem`. Output names the failing depth, e.g. `error 20 at 0 depth lookup: unable to get local issuer certificate` (depth 0 is the leaf, 1 the intermediate).
6. Test a protocol version: `openssl s_client -connect HOST:443 -servername HOST -tls1_2 </dev/null 2>&1 | grep -E "Protocol|Cipher"`. A handshake failure means the server refuses that version. Use `-tls1_3` the same way.
7. Reproduce the client's view with curl: `curl -v --cacert ca.pem https://HOST/`. The `-v` lines show `subject`, `start date`, `expire date`, `issuer`, whether the SAN matched, and `SSL certificate verify ok`. On failure it prints `curl: (60) SSL certificate problem: ...`. To test a name that has no DNS yet, add `--resolve HOST:PORT:IP`.

## Fixes for the common failures

- Untrusted CA (`unable to get local issuer certificate`, curl 60): the client lacks the issuing CA. For a private CA, give the client `--cacert ca.pem` (or install it in the client's trust store). For a public CA, the server is probably missing the intermediate (next item).
- Missing intermediate: the server sends only the leaf, so `s_client` shows one `0 s:` entry and verify fails at depth 0. Fix by serving leaf plus intermediate (nginx `ssl_certificate` wants the full chain file; for `s_server` use `-cert_chain int.pem`). After the fix `s_client` shows two entries and `Verification: OK`.
- Wrong chain order: the file must be leaf first, then intermediates up toward the root. The leaf must be first. Under TLS 1.3 (RFC 8446) the remaining certificates may come in any order and the root can be omitted; older versions need each certificate to certify the one before it. OpenSSL's client accepted a root-then-intermediate order on both TLS 1.3 and 1.2 here, but stricter clients may not. Rebuild with `cat leaf.pem intermediate.pem > fullchain.pem` and re-check the `s:`/`i:` pairs from step 1.
- Expired leaf or intermediate: `verify error:num=10:certificate has expired`. The depth tells you which: depth 0 is the leaf, depth 1 an intermediate. Renew the leaf, or replace a stale intermediate in the served chain with the CA's current one.
- Hostname mismatch: the requested name is not in the SAN list. Reissue with the right `subjectAltName`. Note that an IP address needs an `IP:` SAN entry; `curl https://127.0.0.1` failed with exit 60 on a cert that only listed DNS names.

## Gotchas

- macOS ships LibreSSL as `/usr/bin/openssl` (3.3.6 here). Check `openssl version`. It lacks `x509 -ext` (use `x509 -noout -text | grep -A1 Alternative`), `s_client -verify_hostname`, `verify -verify_hostname`, and the `-not_before/-not_after` options on `x509 -req`. `-dates`, `-subject`, `-issuer`, `-checkend`, `-fingerprint -sha256`, `-tls1_2`, `-servername`, `-CAfile` and `-untrusted` all worked. Its subject prints as `/CN=app.test`, not `CN=app.test`. For the examples above install modern OpenSSL (`brew install openssl`) and call it by full path.
- macOS curl uses the system trust store through its own TLS backend. `curl -k` bypasses verification and made the expired-cert request succeed, so never use it as a fix. It only proves that the cert is the problem.
- `s_client` with an IP address or no `-servername` sends no SNI. On a server with several certs you then get the default one. In a test, `-servername other.test` returned a different (expired) cert than `-noservername`, which is the classic "works for one hostname, fails for another" bug. Always compare both.
- `s_client` verification errors print but the command still exits 0. Read the `Verification` line, or add `-verify_return_error` to make it exit 1 on failure.
- `-checkend N` checks a single cert, the first in the file. It says nothing about the intermediates, so a chain can be valid at the leaf and still fail on an expired intermediate (check each with `-dates`).
- `s_server -cert` loads only the first certificate in a file; chain certificates need `-cert_chain`.
- Serving a test cert: `openssl s_server -accept 127.0.0.1:18443 -cert leaf.pem -key srv.key -www -quiet`. Bind to 127.0.0.1 so nothing else can reach it, and stop it by its PID when done.

## Verify

Make a throwaway cert and serve it:
`openssl req -x509 -newkey rsa:2048 -nodes -keyout k.pem -out c.pem -days 1 -subj "/CN=localhost" -addext "subjectAltName=DNS:localhost"`
`openssl s_server -accept 127.0.0.1:18443 -cert c.pem -key k.pem -www -quiet &`
Then `openssl s_client -connect 127.0.0.1:18443 -servername localhost </dev/null 2>&1 | grep Verification` should print `Verification error: self-signed certificate`, and adding `-CAfile c.pem` should print `Verification: OK`. Finally `openssl x509 -in c.pem -noout -checkend 172800` should print "Certificate will expire" with exit 1 (`-checkend 86400` on a just-made 1-day cert exits 0, since it has a few seconds left; ran both). Kill the server with `kill %1` afterwards.

## Related

- `curl --cacert` and `--resolve` for per-name testing without editing `/etc/hosts`.
