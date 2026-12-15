---
name: api-rate-limiting
description: Design and implement API rate limiting that holds up under abuse and overload. Pick an algorithm (fixed window, sliding window, token bucket, leaky bucket), choose the key, return correct 429 and Retry-After/RateLimit headers, and store counters safely across instances. Use for "add rate limiting", "429 Too Many Requests", "X-Forwarded-For bypass", "limit per API key".
---

# API rate limiting

For a backend developer protecting an API from abuse and overload who needs a limiter that is correct at the edges, hard to bypass, and honest with clients.

## Steps

1. Pick the algorithm by what it lets through at the boundary:
   - Fixed window (counter reset every N s): cheapest, but a client can send the full quota at the end of one window and again at the start of the next, so up to 2x the limit in a short span.
   - Sliding window (log of timestamps, or weighted two-window counter): no boundary double burst. The log is exact but stores one entry per request. The weighted counter is O(1) and approximate.
   - Token bucket (capacity C, refill R/s): allows a burst up to C, then sustains R/s. Idle clients bank tokens up to C only. Default choice for public APIs, and it supports per-request cost.
   - Leaky bucket (queue drained at a fixed rate): output is smooth, so it protects a fragile backend. Bursts are delayed or dropped, not served.
2. Choose the key, and count only what you can trust:
   - Authenticated: limit per user or API key (stable, fair). Add a coarser per-IP limit for unauthenticated routes such as login and signup, keyed on the IP, plus the username for credential stuffing.
   - Never key on `X-Forwarded-For` as received. The client sets it, so rotating the value gets a fresh bucket each time. Use the socket peer address. Behind your own proxy or load balancer, trust the forwarded header only when the TCP peer is a known proxy, and take the entry your proxy appended (the right-most untrusted hop), not the left-most.
   - IPv6: key on the /64 prefix, since one host controls a whole /64.
3. Define the response contract:
   - Status `429 Too Many Requests` (RFC 6585 section 4). The body should explain the condition. `Retry-After` is optional there, but send it: delay-seconds (integer) or an HTTP date, per HTTP semantics.
   - Quota headers are not standardized yet. The IETF draft `draft-ietf-httpapi-ratelimit-headers` (rev -12 when checked, still an Internet-Draft, not an RFC) defines `RateLimit-Policy: "default";q=100;w=60` (quota, window seconds) and `RateLimit: "default";a=50` (available quota). Older revisions and many deployed APIs use `RateLimit-Limit`, `RateLimit-Remaining`, `RateLimit-Reset`, and the parameter names changed between revisions. Pick one set, document it, and recheck the draft before you commit.
   - Per the draft, if both `Retry-After` and `RateLimit` are present, `Retry-After` wins. Avoid rate-limit headers on 3xx.
   - Send the headers on successful responses too, so well-behaved clients can pace themselves. They are advisory and must not be your enforcement.
4. Choose storage:
   - In-process dict plus a lock: fine for one instance. Reading then writing without one lock lets concurrent requests all pass the check. Evict idle keys or memory grows without bound.
   - Shared store (Redis) for several instances: do check-and-update in one atomic step, either a Lua script (`EVAL`) or `INCR` plus `EXPIRE` for fixed windows. Separate GET then SET races. (Redis not run here; see Redis docs.)
   - Use the store's clock, or one monotonic source, for refill math. Mixed instance clocks skew refill.
5. Plan for multi-instance drift. Per-instance counters with N instances give a real limit of N times the configured one when the load balancer spreads requests. Options: a shared store (exact, adds latency and a failure mode), sticky routing by key, or local limits of limit/N (approximate). Decide fail-open vs fail-closed when the store is down. Fail-open for general traffic, fail-closed for login and expensive endpoints.
6. Use cost-based limits when requests differ widely. Charge a bucket `cost` tokens (search 5, export 50, health check 0 or exempt) instead of counting calls. The draft's `c` parameter reports the cost charged.
7. Start from the reference implementation below. It is a stdlib token bucket with a lock, an injectable clock for tests, and a cost parameter.

```python
import threading, time

class TokenBucket:
    def __init__(self, capacity, rate, clock=time.monotonic):
        self.capacity, self.rate, self.clock = capacity, rate, clock
        self.tokens, self.last, self.lock = float(capacity), clock(), threading.Lock()
    def take(self, cost=1):                       # returns (allowed, retry_after_s)
        with self.lock:
            now = self.clock()
            self.tokens = min(self.capacity, self.tokens + (now - self.last) * self.rate)
            self.last = now
            if self.tokens >= cost:
                self.tokens -= cost; return True, 0.0
            return False, (cost - self.tokens) / self.rate
```

Keep one bucket per key in a dict guarded by its own lock, and evict idle keys. In the HTTP handler, key on `self.client_address[0]`, answer 429 when denied, and send `Retry-After: ceil(wait)`.

## Gotchas

- Refill is computed lazily on each call, with no timer thread. Use `time.monotonic()`, not `time.time()`, which can jump with clock changes.
- `Retry-After` must be a whole number of seconds. Round up (`math.ceil`), or clients retry just too early and get denied again.
- A cost larger than `capacity` can never succeed, so reject it as a 4xx before it reaches the bucket. Otherwise `retry_after` is a lie.
- Counting denied requests against the quota (some sliding-log designs do) punishes clients that retry politely. Decide deliberately.
- Rate limiting is not authentication or authorization. Put it before expensive work (DB, auth hashing) but after cheap rejection of malformed requests.
- Clients retrying in lockstep after the same `Retry-After` stampede together. Tell clients to add jitter.
- Under heavy abuse, shed load at the edge (CDN, proxy, WAF). A limiter inside the app still spends a request's worth of CPU per rejected call.

## Verify

Write the class above plus a few asserts into `bucket.py`, driven by a fake clock (`clock=lambda: t[0]`) so no sleeping is needed, and run `python3 -I bucket.py`. With capacity 5 and rate 1/s I got:

```
burst of 20 at t=0: allowed 5 denied 15
retry_after 1.0
after 3s refill, 5 tries: allowed 3 denied 2
after long idle: allowed 5 (capped at capacity)
```

Then serve it from `http.server` bound to `127.0.0.1:18081` only and hit it with a different spoofed header each time:

```
for i in $(seq 1 7); do curl -s -o /dev/null -w "%{http_code} " -H "X-Forwarded-For: 9.9.9.$i" http://127.0.0.1:18081/; done
# 200 200 200 200 200 429 429   (spoofing did not buy new buckets)
curl -si http://127.0.0.1:18081/ | head -6
# HTTP/1.0 429 Too Many Requests ... RateLimit-Policy: "default";q=5;w=5
# RateLimit: "default";a=0   Retry-After: 1
```

After about 2 s the same URL returned `200` again, so refill works. If the first seven calls are not 5 and 2, your key is wrong or your lock is missing.

## Related

- RFC 6585 (429). IETF `draft-ietf-httpapi-ratelimit-headers` (check the latest revision).
- Redis Lua and `INCR`/`EXPIRE` patterns were checked against general knowledge only (not run here).
