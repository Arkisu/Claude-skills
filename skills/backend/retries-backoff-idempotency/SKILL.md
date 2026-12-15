---
name: retries-backoff-idempotency
description: Make HTTP retries safe. Which failures to retry (timeout, 429, 502/503/504) vs not, exponential backoff with full jitter, cap and deadline, honoring Retry-After, and Idempotency-Key for POST so retries never double-charge. Use for "add retries", "flaky API", "duplicate charge", "idempotency key", "429 handling".
---

# Retries, backoff and idempotency

For a developer who calls flaky APIs, or builds an API that clients will retry, and must not turn a retry into a duplicate side effect.

## Steps

1. Classify each failure before retrying. Retry: connect errors and timeouts, 408, 429, 502, 503, 504 (500 only if the call is safe to repeat). Never retry other 4xx (400, 401, 403, 404, 422): the same request fails the same way. A timeout on POST means the outcome is unknown, so retry only with an idempotency key.
2. Pick the delay: `random.uniform(0, min(cap, base * 2**attempt))` ("full jitter"). Jitter stops many clients retrying in lockstep; the cap stops waits growing without bound. Use e.g. base 0.2 s, cap 5 s.
3. Bound the work: a max attempt count and a total deadline. Stop when elapsed time plus the next delay would exceed the deadline. Also keep a retry budget (e.g. retries at most 10% of requests) so an outage is not multiplied by every caller retrying.
4. Honor `Retry-After` on 429/503 as a floor under your own delay. RFC 9110 allows two forms: whole seconds (`Retry-After: 120`) or an HTTP-date. Parse both; ignore garbage. A server hint beats your guess.
5. Make retried writes idempotent. GET, PUT, DELETE are idempotent by definition; POST is not. Client: generate one random key (UUID) per logical operation, send `Idempotency-Key: <key>`, reuse the same key on every retry of that operation.
6. Server: store key, a fingerprint of the body, and the response. Claim the key atomically before doing work. Then:
   - key new: do the work, save the response, return it
   - key seen, response saved: replay the saved response, no new work
   - key seen, still running: 409 (the IETF draft says SHOULD)
   - key seen, different body: 422 (draft says SHOULD)
   - key missing on a route that requires it: 400 (draft says SHOULD)
   Expire stored keys after a documented window (e.g. 24 h). Use a database unique constraint, not an in-memory dict, if there is more than one process.
7. Accept at-least-once delivery. Retries mean a server may see a request twice; even with keys, downstream consumers need to dedupe too. Do the key claim and the side effect in one transaction where you can.

Core client loop (fragment: `send`, `method`, `has_key`, `t0`, `GaveUp` and the knobs are yours to define):

```python
def retry_after(h):
    if not h: return None
    if h.isdigit(): return int(h)
    try: return max(0.0, email.utils.parsedate_to_datetime(h).timestamp() - time.time())
    except (TypeError, ValueError): return None

for i in range(attempts):
    try: return send()                      # 2xx
    except HTTPError as e:
        retryable = {408, 429, 502, 503, 504} | ({500, 409} if has_key or method != "POST" else set())
        if e.code not in retryable: raise
        hint = retry_after(e.headers.get("Retry-After"))
    except (TimeoutError, URLError, ConnectionError):
        if method == "POST" and not has_key: raise
        hint = None
    delay = max(hint or 0, random.uniform(0, min(cap, base * 2**i)))
    if time.monotonic() - t0 + delay > deadline or i == attempts - 1: raise GaveUp
    time.sleep(delay)
```

## Demo to prove it (localhost only)

Write a stdlib `ThreadingHTTPServer` on 127.0.0.1:18082 with: a GET that returns 503 plus `Retry-After: 1` three times then 200; `POST /charge-naive` that counts a charge, then sleeps past the client timeout on its first call; `POST /charge` that implements step 6. Run the client against it and expect:

```
GET: (200, ...) delays [1, 1, 1]            # Retry-After floor beat the small jitter
after naive retry: charges 2                # one logical payment, charged twice
keyed, 3 concurrent threads: all 200, same charge_no   # 409s were retried, then replayed
same key, other body: 422        no key: 400
```

Without a hint, delays are random: for base 0.2 and cap 5 the upper bounds per attempt are 0.2, 0.4, 0.8, 1.6, 3.2, 5, 5.

## Gotchas

- Retrying a POST after a read timeout is the classic double charge: the server finished the work, only the reply was lost. Timeouts do not mean "did not happen".
- Retry only at one layer. SDK, proxy and app each retrying 3 times is 27 requests per call.
- Claim the key before working, not after. Saving only at the end lets two concurrent duplicates both run (the 409 path exists for this).
- Do not save responses for failures that are retryable (5xx), or the client replays the error forever; delete the claim so a retry can run. This is our own practice, not something the idempotency draft specifies, and the demo does not implement it.
- Fingerprint the body, or a reused key with a different payload silently returns the wrong result.
- Plain exponential backoff without jitter makes retry storms; jitter-free fixed sleeps are worse.
- A `Retry-After` HTTP-date depends on the server clock; clamp negatives to 0 and cap huge values to your deadline.

## Verify

Run the demo server and client. Pass if the naive path shows 2 charges for one payment, the keyed path with 3 concurrent identical requests yields exactly one new charge and identical bodies, and the 503 case waits at least 1 s per attempt. Header semantics checked against MDN and the IETF `draft-ietf-httpapi-idempotency-key-header` (draft, may change; RFC 9110 text on Retry-After read via MDN (section 10.2.3) only, not fully re-read).

## Related

- Datastore-style dedupe for payments: apply the same claim-then-work idea with a unique index.
