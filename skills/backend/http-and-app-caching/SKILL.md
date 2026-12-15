---
name: http-and-app-caching
description: Make an API faster with HTTP caching headers (Cache-Control, ETag/304, Vary, s-maxage, stale-while-revalidate) and an app-level TTL cache with stampede protection. Use for "add caching", "ETag 304", "cache-aside", "thundering herd", "cache stampede", "stale data", "is this response safe to cache".
---

# HTTP and application caching

For a backend developer who wants a faster API without serving stale or private data: decide per endpoint what may be cached, by whom, for how long, then add an app cache that survives a burst of misses.

## Steps

1. Classify every endpoint first. Sensitive data (tokens, personal records): `Cache-Control: no-store`. Other per-user data: `private, max-age=N`. Public and shared: `public` with a lifetime. Why: one wrong `public` on user data leaks it to every user behind a CDN or proxy.
2. Pick the header per class (semantics per RFC 9111 and MDN):
   - `max-age=N`: reuse without asking the server for N seconds.
   - `no-cache`: may store, but must revalidate before every reuse. `no-store`: do not store anywhere.
   - `private`: only the browser's own cache may store it. `public`: shared caches may too.
   - `s-maxage=N`: lifetime for shared caches only; overrides `max-age` there, ignored by browsers.
   - `stale-while-revalidate=N` (RFC 5861, not in RFC 9111): serve stale for N more seconds while refreshing. Not every cache implements it, so treat it as a bonus.
3. Add validators so expired entries cost a 304 instead of a body. Compute `ETag` from the response bytes (quoted string); on `If-None-Match` match return `304` with no body and the same `ETag`/`Cache-Control`/`Vary`. Use `Last-Modified` only with a real modification time; ETag is the safer default.
4. Set `Vary` for every request header that changes the body (`Accept-Encoding`, `Accept-Language`). A missing `Vary` serves one user's variant to another.
5. Add a cache-aside TTL cache: check cache, on miss load from the source, store with expiry. Key on everything the result depends on (resource, id, tenant, locale, version), e.g. `item:v2:{tenant}:{id}`. Never put a user's data under a key without the user id.
6. Add single-flight so a miss under load triggers one backend call, not one per waiting request (stampede): per-key lock plus a re-check after acquiring it.
7. Cache negative results ("not found") with a shorter TTL than hits so a missing id cannot hammer the database. The sample's loader returns `{}`, cached like any value (it reuses the main TTL; pass a smaller one in real code), and the handler answers 404 with `max-age=10`.
8. Invalidate on write: delete or overwrite the key in the same code path that writes the source; keep TTL as the safety net. To drop a whole family of keys at once, version the key (`v2`).
9. Complete runnable example, stdlib only, loopback, run as `srv.py` (ran here, Python 3.15):

```python
import hashlib, json, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

class TTLCache:
    """cache-aside with TTL and per-key single-flight."""
    def __init__(self, ttl=30, single_flight=True):
        self.ttl, self.sf = ttl, single_flight
        self.data, self.locks, self.guard = {}, {}, threading.Lock()
    def _fresh(self, k):
        e = self.data.get(k)
        return e[1] if e and e[0] > time.monotonic() else None
    def get(self, k, loader):
        v = self._fresh(k)
        if v is not None: return v
        if not self.sf: return self._fill(k, loader)
        with self.guard: lock = self.locks.setdefault(k, threading.Lock())
        with lock:                      # one loader per key; the rest wait here
            v = self._fresh(k)          # re-check: the winner has filled it
            return v if v is not None else self._fill(k, loader)
    def _fill(self, k, loader):
        v = loader(k)                   # loader returns {} for "not found": cached too (negative)
        self.data[k] = (time.monotonic() + self.ttl, v)
        return v

ITEMS = {"7": {"id": 7, "name": "sword"}}
cache = TTLCache(ttl=30)

class H(BaseHTTPRequestHandler):
    def send(self, code, body=b"", headers=None):
        self.send_response(code)
        for k, v in (headers or {}).items(): self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        if self.path == "/private":
            return self.send(200, b'{"me":1}', {"Cache-Control": "no-store"})
        if not self.path.startswith("/items/"): return self.send(404)
        item = cache.get("item:v2:" + self.path[7:], lambda k: ITEMS.get(k.rsplit(":", 1)[1], {}))
        if not item: return self.send(404, b"", {"Cache-Control": "max-age=10"})
        body = json.dumps(item).encode()
        etag = '"%s"' % hashlib.sha256(body).hexdigest()[:16]
        h = {"ETag": etag, "Cache-Control": "public, max-age=5, stale-while-revalidate=30", "Vary": "Accept-Encoding"}
        if etag in [t.strip() for t in self.headers.get("If-None-Match", "").split(",")]:
            return self.send(304, b"", h)
        self.send(200, body, h)

if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 19090), H).serve_forever()
```

## Gotchas

- Shared caches do not store responses to requests with `Authorization` unless the response explicitly allows it (`public`, `s-maxage`, `must-revalidate`). Do not add those to authenticated responses.
- A strong ETag from a body hash needs the body built first; for expensive bodies derive it from a version or `updated_at`.
- Without the re-check inside the lock, waiters reload one after another and you save nothing.
- A loader exception does not poison the cache: nothing is stored when `loader` raises, and `with` releases the lock.
- The sample never evicts and the lock dict grows. `shortcut: unbounded in-process dict, use an LRU or Redis with maxmemory in production.` In-process caches are per worker, so invalidation does not cross processes.
- Single-flight is per process. Across instances use a short Redis lock (`SET key val NX PX`) or accept N misses.
- `http.server` is for tests, not production.

## Verify

Start the server (`python3 srv.py &`, port 19090 here), then compare a 200 with a conditional 304:

```sh
curl -si 127.0.0.1:19090/items/7                      # 200, ETag, Cache-Control, Vary
curl -si -H 'If-None-Match: "<etag from above>"' 127.0.0.1:19090/items/7   # 304, empty body
curl -si 127.0.0.1:19090/items/abc | head -1          # 404 (negative, cached)
curl -si 127.0.0.1:19090/private | grep -i cache      # no-store
```

Stampede test, 50 threads on one cold key, count loader calls. The `__main__` guard lets this import `srv` without starting the server.

```python
import threading, time
from srv import TTLCache
for sf in (False, True):
    n = 0
    def loader(k):
        global n; n += 1; time.sleep(0.1); return {"k": k}
    c = TTLCache(ttl=30, single_flight=sf)
    ts = [threading.Thread(target=c.get, args=("x", loader)) for _ in range(50)]
    [t.start() for t in ts]; [t.join() for t in ts]
    print(sf, n)
```

Observed here: 200, then 304 with the same headers, 404, `no-store`; `False 50`, `True 1`. Header semantics were checked against MDN and RFC 9111 only; `stale-while-revalidate` in a real CDN was not tested.

## Related

- RFC 9111 (HTTP Caching), RFC 5861 (stale-while-revalidate), MDN "Cache-Control".
