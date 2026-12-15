---
name: http-security-headers-audit
description: Audit and set HTTP security response headers on a web app you own: CSP (report-only first), HSTS and preload risks, nosniff, Referrer-Policy, Permissions-Policy, frame-ancestors vs X-Frame-Options, cookie flags, CORS reflected Origin. Use for "harden my headers", "add CSP", "security headers audit".
---

# HTTP security headers audit

For a developer hardening a web app they own: find missing or unsafe response headers, set them safely, and prove it with a repeatable check.

## Steps

1. Capture the baseline from your own dev or staging URL: `curl -sI -H 'Origin: https://evil.invalid' https://your-app.test/`. The fake Origin exposes CORS reflection. Use `curl -si` (GET) if your server rejects HEAD. Save the output to diff later.
2. Save the checker below as `check_headers.py` and run `python3 -I check_headers.py URL`. It exits 1 and lists each problem, so it can gate CI. It judges CSP only for a missing policy, `'unsafe-inline'` in `script-src` (or `default-src`) without a nonce/hash, and missing `frame-ancestors`; read the CSP yourself. It audits 3xx/4xx/5xx responses too and does not follow redirects, so run it on the redirect and error URLs separately.
3. Roll out CSP as `Content-Security-Policy-Report-Only` first. Start with: `default-src 'self'; script-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'`. Collect violations (add a `report-to`/`report-uri` endpoint), fix them, then rename the header to `Content-Security-Policy`.
4. Avoid `unsafe-inline` in `script-src`: it cancels most XSS protection. Move inline scripts to files, or use a fresh random nonce per response (`script-src 'nonce-<random>'`) or hashes. A nonce reused across responses is no nonce.
5. Clickjacking: use CSP `frame-ancestors` (`'none'`, `'self'`, or an origin list). Add `X-Frame-Options: DENY` or `SAMEORIGIN` only as a fallback for old browsers. `frame-ancestors` is ignored in a `<meta>` CSP, so it must be a header.
6. HSTS (HTTPS responses only; browsers ignore it over plain HTTP): ramp up. `max-age=300`, then a day, a week, then `max-age=31536000; includeSubDomains`. Add `preload` and submit to hstspreload.org only when every subdomain, now and future, will serve HTTPS. Preload needs max-age >= 31536000, `includeSubDomains` and `preload`, and removal takes months to reach browsers.
7. Set the small headers: `X-Content-Type-Options: nosniff`; `Referrer-Policy: strict-origin-when-cross-origin` (or `no-referrer` if nothing needs it); `Permissions-Policy: camera=(), microphone=(), geolocation=()`, listing only the features you do not use.
8. Cookies: session and auth cookies get `Secure; HttpOnly; SameSite=Lax` (`Strict` if no cross-site navigation must be logged in; `SameSite=None` requires `Secure` and is only for genuine cross-site use). Set them in your framework's session config, not by hand.
9. CORS: never echo the request `Origin` back, and never combine a reflected or wildcard origin with `Access-Control-Allow-Credentials: true` (browsers reject `*` with credentials; reflection defeats the same-origin policy and lets any site read logged-in responses). Compare `Origin` to an exact allowlist, send that single value, and add `Vary: Origin`. Public, cookie-free APIs can use `*`.
10. Rerun step 1 and 2 and compare to the baseline. Apply headers at one layer (reverse proxy or app middleware), not both, so values do not duplicate.

## Checker

```python
import sys, urllib.request, urllib.error
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k): return None  # 3xx surfaces as HTTPError
url = sys.argv[1]
req = urllib.request.Request(url, headers={"Origin": "https://evil.invalid"})
try: h = urllib.request.build_opener(NoRedirect).open(req).headers
except urllib.error.HTTPError as e: h = e.headers  # 3xx/4xx/5xx headers are audited too
bad = []
csp = h.get("Content-Security-Policy") or h.get("Content-Security-Policy-Report-Only")
if not csp: bad.append("no Content-Security-Policy(-Report-Only)")
else:
    d = {}
    for p in csp.split(";"):
        t = p.split()
        if t: d.setdefault(t[0].lower(), [x.lower() for x in t[1:]])
    s = d.get("script-src") or d.get("default-src")
    if s is None: bad.append("CSP has no script-src or default-src")
    elif "'unsafe-inline'" in s and not any(x.startswith(("'nonce-", "'sha")) or x == "'strict-dynamic'" for x in s):
        bad.append("CSP script-src allows 'unsafe-inline' (no nonce/hash)")  # with a nonce/hash it is ignored
    if "frame-ancestors" not in d and not h.get("X-Frame-Options"): bad.append("no frame-ancestors / X-Frame-Options")
if url.startswith("https") and not h.get("Strict-Transport-Security"): bad.append("no Strict-Transport-Security")
if (h.get("X-Content-Type-Options") or "").lower() != "nosniff": bad.append("X-Content-Type-Options is not nosniff")
for n in ("Referrer-Policy", "Permissions-Policy"):
    if not h.get(n): bad.append("no " + n)
for c in h.get_all("Set-Cookie") or []:
    a = {x.split("=")[0].strip().lower() for x in c.split(";")[1:]}
    miss = [f for f in ("secure", "httponly", "samesite") if f not in a]
    if miss: bad.append(f"cookie {c.split('=')[0]} missing {','.join(miss)}")
if h.get("Access-Control-Allow-Origin") == "https://evil.invalid":
    bad.append("CORS echoes the request Origin")
print("\n".join(bad) or "all checked headers present")
sys.exit(1 if bad else 0)
```

## Gotchas

- Python's `http.server` answers `HEAD` with 501 unless you define `do_HEAD`, so `curl -sI` against a quick test server looks broken. Define it, and send no body on HEAD.
- Report-only mode ignores the `sandbox` directive, and a report-only policy cannot be delivered via `<meta>`; use a real header.
- CSP `connect-src`, `img-src`, `style-src` and third-party widgets (analytics, fonts, payment frames) are what usually break; read the violation reports before enforcing.
- HSTS on `localhost` or a shared parent domain can lock out other apps for the max-age; test on a throwaway hostname with a short max-age.
- The cookie check parses attributes after the first `;`, but it is still a smoke test: it does not validate values (`SameSite=None` without `Secure`, `Max-Age`).
- Error pages, redirects, static files and CDN responses often skip your middleware; run the checker on those URLs too (a 404 and a 302 path).

## Verify

Run a local test server on `127.0.0.1` that reflects Origin and sets a bare cookie, then a hardened one. Weak: `check_headers.py` exits 1 and reports unsafe-inline, missing frame-ancestors, nosniff, Referrer-Policy, Permissions-Policy, cookie flags (a `securehttponlysamesite=1` attribute is caught) and Origin echo, with exit 1 on `/`, a 404 and a 302 path. Hardened (nonce plus `'unsafe-inline'` fallback, `style-src 'unsafe-inline'`, allowlisted CORS only): exit 0 on all three. On hardened, `curl -sI -H 'Origin: https://evil.invalid'` returns no `Access-Control-Allow-Origin` (only the allowlisted origin gets one). Run on macOS with Python 3.15 and curl; MDN, OWASP and hstspreload.org docs were checked for CSP, HSTS and preload rules (not run here: real preload submission, browser enforcement of CSP).

## Related

- OWASP HTTP Headers and Content Security Policy cheat sheets; MDN CSP guide.
