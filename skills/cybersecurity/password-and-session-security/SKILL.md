---
name: password-and-session-security
description: Implement login safely - slow salted password hashing (scrypt, argon2, bcrypt), constant-time compare, rehash on login, reset tokens, session ids vs JWT pitfalls, cookie flags, rate limiting. Use for "how do I store passwords", "hash passwords in Python", "is my JWT secure", "password reset token", "secure session cookie".
---

# Password and session security

For a backend developer building login who needs credentials stored, checked and sessioned without turning a database leak into a full account takeover.

## Steps

1. Hash passwords with a slow, salted function. Prefer argon2id (`argon2-cffi`) or scrypt; both are memory-hard. bcrypt is slow but not memory-hard (acceptable if already in use, with the 72-byte caveat below). Stdlib only: `hashlib.scrypt(pw, salt=os.urandom(16), n=2**17, r=8, p=1, maxmem=256*1024*1024, dklen=32)`. n=2^17, r=8, p=1 is the OWASP minimum for scrypt; argon2id minimum is 19 MiB, 2 iterations, parallelism 1 (OWASP Password Storage Cheat Sheet, checked in docs, not run). Never use plain SHA-256/MD5 - they are fast, which helps the attacker.
2. Store the parameters with the hash so you can change them later, for example `scrypt$n$r$p$salt_hex$hash_hex`. A unique random salt per user defeats rainbow tables and makes equal passwords hash differently.
3. Compare with `hmac.compare_digest(computed, stored)` on bytes. `==` returns at the first differing byte, which leaks timing.
4. Rehash on login. After a successful verify, if the stored parameters are weaker than your current target, hash the just-typed password with the new parameters and overwrite the record. This is the only moment you hold the plaintext.
5. Never log, email, echo or put passwords in error reports. Scrub request bodies from access logs and exception handlers. Email a reset link, never the old or a new password.
6. Reset tokens: generate with `secrets.token_urlsafe(32)` (43 chars, 256 bits), email it, and store only `sha256(token)` plus user id and expiry (15-60 minutes). Make it single-use: delete the row in the same transaction that sets the new password. Look up by hash, so a leaked table does not hand out working links. After a reset, invalidate all of that user's sessions.
7. Choose sessions over JWT for a normal web app. A random opaque session id (`secrets.token_urlsafe(32)`) stored server side can be revoked by deleting the row. A JWT is valid until `exp` and cannot be recalled without adding a server-side denylist, which is a session store again. If you do use JWT (RFC 8725, checked in docs):
   - Pin the accepted algorithm list in the verifier; never take `alg` from the token. Reject `alg: none`.
   - Always verify the signature before reading any claim; decoding is not verifying.
   - Check `exp`, `iss`, `aud`. Keep access tokens short (minutes), with a revocable refresh token.
   - Do not put secrets in the payload; it is only base64.
8. Cookie flags for the session id: `HttpOnly` (JS cannot read it), `Secure` (HTTPS only), `SameSite=Lax` or `Strict` (CSRF defence), `Path=/`, a `Max-Age`. Issue a new session id at login to prevent fixation.
9. Rate limit and lock out: limit per account and per IP, with exponential backoff or a temporary lock rather than a permanent one (a permanent lock lets an attacker lock out users). Timing must not reveal which accounts exist: for an unknown user, verify against a dummy hash built with the CURRENT parameters (rebuild it when you change them), and send reset emails asynchronously (queue or thread) so the known-account path is not slower. Identical messages are not enough on their own.
10. Return one generic message for every failure ("Invalid email or password"), and the same for reset requests ("If that account exists, we sent an email"). Specific messages enable account enumeration.

## Gotchas

- `hashlib.scrypt` with n=2^15 or more and the default `maxmem` raises `ValueError: ... memory limit exceeded`. Memory is about 128*r*n bytes (128 MiB at n=2^17), so pass `maxmem` explicitly.
- Cost on this Mac (r=8, p=1): n=2^12 7 ms, 2^14 25 ms, 2^15 43 ms, 2^17 169 ms. Tune so one hash takes roughly 100-500 ms on production hardware, and remember concurrent logins multiply memory use, so rate limit before hashing.
- Python's own `==` on hex strings is not constant time; compare bytes with `compare_digest`.
- A passing `verify` with outdated parameters should still log the user in; the rehash is silent.
- Do not truncate or silently normalise passwords; bcrypt only reads the first 72 bytes. Prefer argon2id/scrypt. If you must pre-hash for bcrypt, never feed it a raw digest (it can contain NUL bytes, which some bcrypt libraries treat as end of string) and never an unkeyed hash (a leaked table then enables password shucking with cracked fast-hash dumps). Use `base64(HMAC-SHA256(server_side_key, password))`, with the key outside the database.
- Store the token hash, not the token, for reset and "remember me" cookies as well.

## Verify

Run a small script (stdlib only) that:
1. Hashes at two costs and prints timings (expect the higher cost to be several times slower).
2. Verifies a right and a wrong password through `hmac.compare_digest`; expect True/False.
3. Signs a token as `base64(payload).base64(hmac_sha256(key, payload))`, edits the payload to `"role":"admin"` keeping the old signature, and confirms verification returns nothing. An expired token must also be rejected.

4. Timing gap (run here, scrypt n=2^14, 0.2 s fake SMTP): naive login known 20.1 ms vs unknown 0.0 ms; with the dummy hash 19.0 vs 19.0 ms. Sync reset known 202.8 ms vs unknown 0.0 ms; async 0.2 vs 0.0 ms. Sketch:
   ```python
   DUMMY = h(b"x", DUMMY_SALT)                      # same n, r, p as real hashes
   s, d = USERS.get(u, (DUMMY_SALT, DUMMY))         # always exactly one hash
   ok = hmac.compare_digest(h(pw, s), d) and u in USERS
   threading.Thread(target=send_mail, daemon=True).start()  # reset: do not wait on SMTP; use a real queue in prod
   ```

Checks 1-4 were run and behaved as stated (the bcrypt/HMAC pre-hash advice not run here). Also confirm with `curl -i` against your localhost login that `Set-Cookie` carries `HttpOnly; Secure; SameSite` (Python's `http.cookies.SimpleCookie` emitted these attributes here; your framework's output not run here).

## Related

- RFC 8725 (JWT Best Current Practices), OWASP Password Storage and Session Management cheat sheets.
