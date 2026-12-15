---
name: background-job-reliability
description: Make background jobs and queue workers reliable - idempotent handlers, leases and heartbeats, retries with backoff, dead-letter tables, poison messages, outbox pattern, graceful shutdown, queue depth/age metrics. Use for "job runs twice", "worker crashed and job is stuck", "retry storm", "move slow work out of the request".
---

# Background job reliability

For a backend developer moving slow or fragile work out of the request path who needs jobs that survive crashes, retries and duplicates.

## Steps

1. Pick the delivery guarantee. Use at-least-once (claim, run, ack after success): a crash means a re-run. At-most-once (ack before run) silently loses work on a crash. Exactly-once does not exist across a process boundary; build "at-least-once + idempotent handler".
2. Make every handler idempotent. Give each job a stable idempotency key (order id, event id; never a value generated at execution time). In one transaction: insert the key into a `done` table, apply the effect only if a row was inserted, and delete/ack the job. SQLite: `INSERT OR IGNORE INTO done VALUES(?)`. Postgres: `INSERT INTO done VALUES(%s) ON CONFLICT DO NOTHING` (not run here). Effects outside your DB (email, payment API) need the provider's idempotency key or a "sent" row written before the call.
3. Claim atomically with a lease, not a flag. One statement picks and marks the job, so two workers cannot take the same row. SQLite 3.35+ supports `RETURNING` (check: `python3 -c "import sqlite3;print(sqlite3.sqlite_version)"`):
   ```sql
   UPDATE jobs SET attempts=attempts+1, lease_until=:now+:lease, worker=:me WHERE id=(
     SELECT id FROM jobs WHERE run_at<=:now AND (lease_until IS NULL OR lease_until<:now)
     ORDER BY id LIMIT 1) RETURNING id, kind, payload, attempts
   ```
   Expired leases are claimable by the same query, so a crashed worker's job is re-claimed with no sweeper. On SQS this is the visibility timeout. Postgres (per PG docs, not run here); `SKIP LOCKED` skips rows other workers hold, which the docs say suits queue-like tables with multiple consumers:
   ```sql
   UPDATE jobs SET attempts=attempts+1, lease_until=:now+:lease, worker=:me WHERE id=(
     SELECT id FROM jobs WHERE run_at<=:now AND (lease_until IS NULL OR lease_until<:now)
     ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED) RETURNING id, kind, payload, attempts
   ```
4. Size the lease above the p99 job time, and heartbeat long jobs: `UPDATE jobs SET lease_until=:now+:lease WHERE id=:id AND worker=:me AND lease_until>:now`; stop work if 0 rows change (you lost the lease; someone else may be running it). (Heartbeat not run here.)
5. Retry with exponential backoff (plus jitter in production): on failure set `run_at = now + base * 2**attempts` and clear the lease. Increment `attempts` at claim time so crashes count too.
6. Cap attempts. At `MAX_ATTEMPTS`, copy the row plus the error into a `dead_letter` table and delete it from `jobs`, in one transaction. A poison message (one that always fails) then stops burning retries. Alert on dead-letter growth; add a replay command for after the fix.
7. Use the outbox pattern for "write DB and enqueue". Never commit then enqueue (crash between = lost job) or enqueue then commit (job sees no row). Insert the business row and an `outbox` row in one transaction; a relay copies outbox rows into the queue and deletes them. The relay can repeat a message after a crash, which step 2 absorbs. (Outbox not covered by the demo below.)
8. Control ordering and concurrency. Queues give no global order once there is retry or more than one worker. If order matters per entity, allow one in-flight job per entity id rather than going single-threaded. Cap workers to what downstream systems tolerate.
9. Shut down gracefully: on SIGTERM stop claiming, let in-flight jobs finish within a deadline (orchestrator grace period above the job time), and release leases of anything unfinished. A hard kill is still safe because of the lease.
10. Observe it. Alert on queue depth, oldest ready job age, dead-letter count and retry rate; age matters more than depth. Count only jobs that are due and unleased:
    ```sql
    SELECT count(*), round(:now-min(run_at),1) FROM jobs WHERE run_at<=:now AND (lease_until IS NULL OR lease_until<:now)
    ```

## Gotchas

- SQLite: one connection per thread, `isolation_level=None` with explicit `BEGIN IMMEDIATE` for writes (plain `BEGIN` then write can fail on lock upgrade), `busy_timeout` plus WAL; otherwise "database is locked".
- Lease shorter than the job means two workers run it at once. Idempotency, not the lease, is the real safety net.
- Ack in a separate transaction from the effect leaves a window for duplicates; put effect, idempotency row and ack in one.
- A handler that catches everything hides failures from retry and dead-lettering. Let exceptions out.
- A SQLite queue suits one machine; for several hosts use Postgres or a managed queue.

## Verify

Save as `q.py` and run `python3 q.py` (SQLite only, Python `sqlite3`, ran here on SQLite 3.55.0). It seeds a normal job, a job that "crashes" once (no ack), two jobs with one key, and a poison job, then runs 3 workers:

```python
import sqlite3, threading, time, json, os
DB, LEASE, MAX = "q.db", 1.0, 3
def conn():
    c = sqlite3.connect(DB, timeout=10, isolation_level=None)  # autocommit; explicit BEGIN below
    c.execute("PRAGMA busy_timeout=10000"); return c
def claim(c, me):
    now = time.time()
    return c.execute("""UPDATE jobs SET attempts=attempts+1, lease_until=:now+:lease, worker=:me WHERE id=(
        SELECT id FROM jobs WHERE run_at<=:now AND (lease_until IS NULL OR lease_until<:now) ORDER BY id LIMIT 1)
        RETURNING id, kind, payload, attempts""", dict(now=now, lease=LEASE, me=me)).fetchone()
def handle(c, kind, key, me, jid):
    if kind == "poison": raise ValueError("bad payload")
    if kind == "crash" and not os.path.exists(DB + ".crashed"):
        open(DB + ".crashed", "w").close(); raise SystemExit  # simulated death: no ack
    c.execute("BEGIN IMMEDIATE")  # effect + idempotency row + ack in one transaction
    if c.execute("INSERT OR IGNORE INTO done VALUES(?)", (key,)).rowcount:
        c.execute("INSERT INTO effects VALUES(?,?)", (key, f"{me} ran job {jid}"))
    else: print(f"  [{me}] job {jid} key={key} already done, skipping")
    c.execute("DELETE FROM jobs WHERE id=?", (jid,)); c.execute("COMMIT")
def worker(me, stop):
    c = conn()
    while not stop.is_set():
        j = claim(c, me)
        if not j: time.sleep(0.1); continue
        jid, kind, payload, attempts = j
        try: handle(c, kind, json.loads(payload)["key"], me, jid)
        except SystemExit: print(f"  [{me}] CRASH on job {jid} (lease left to expire)"); return
        except Exception as e:
            c.execute("BEGIN IMMEDIATE")
            if attempts >= MAX:
                c.execute("INSERT INTO dead_letter SELECT id,kind,payload,attempts,? FROM jobs WHERE id=?", (repr(e), jid))
                c.execute("DELETE FROM jobs WHERE id=?", (jid,)); print(f"  [{me}] job {jid} -> dead letter after {attempts}")
            else:  # exponential backoff, release lease
                c.execute("UPDATE jobs SET run_at=?, lease_until=NULL WHERE id=?", (time.time()+0.2*2**attempts, jid))
                print(f"  [{me}] job {jid} failed attempt {attempts}, retry later")
            c.execute("COMMIT")
if __name__ == "__main__":
    for f in (DB, DB+"-wal", DB+"-shm", DB+".crashed"):
        if os.path.exists(f): os.remove(f)
    c = conn(); c.executescript("""PRAGMA journal_mode=WAL;
      CREATE TABLE jobs(id INTEGER PRIMARY KEY, kind, payload, attempts DEFAULT 0, run_at REAL DEFAULT 0, lease_until REAL, worker);
      CREATE TABLE dead_letter(id INTEGER PRIMARY KEY, kind, payload, attempts, error);
      CREATE TABLE done(idem_key TEXT PRIMARY KEY); CREATE TABLE effects(idem_key, note);""")
    for k, kind in [("a","ok"),("b","crash"),("dup","ok"),("dup","ok"),("p","poison")]:
        c.execute("INSERT INTO jobs(kind,payload,run_at) VALUES(?,?,?)", (kind, json.dumps({"key": k}), time.time()))
    M = "SELECT count(*), round(:now-min(run_at),1) FROM jobs WHERE run_at<=:now AND (lease_until IS NULL OR lease_until<:now)"
    print("metrics before:", c.execute(M, dict(now=time.time())).fetchone())
    stop = threading.Event(); ts = [threading.Thread(target=worker, args=(f"w{i}", stop)) for i in range(3)]
    [t.start() for t in ts]
    while c.execute("SELECT count(*) FROM jobs").fetchone()[0]: time.sleep(0.2)
    stop.set(); [t.join() for t in ts]
    print("effects:", c.execute("SELECT * FROM effects ORDER BY idem_key").fetchall())
    print("dead_letter:", c.execute("SELECT id,kind,attempts,error FROM dead_letter").fetchall())
    print("metrics after:", c.execute(M, dict(now=time.time())).fetchone())
```

Expected: `metrics before: (5, 0.0)`; a CRASH line, and that job re-claimed by another worker after the 1 s lease; one `already done, skipping`; poison job dead-lettered after 3 attempts; `effects` has one row per key (`a`, `b`, `dup`); `metrics after: (0, None)`. Worker names and order vary per run.

## Related

- Idempotency keys on HTTP APIs follow the same insert-or-ignore pattern.
