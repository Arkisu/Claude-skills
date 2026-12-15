---
name: flaky-test-diagnosis
description: Diagnose and fix flaky tests that pass sometimes and fail sometimes. Reproduce with loop runs, fixed seeds, shuffled order and load, classify the cause (time, shared state, network, races, leaks), bisect to the polluting test, apply the fix, set a quarantine policy. Use for "flaky test", "passes locally fails in CI", "intermittent failure".
---

# Flaky test diagnosis

For a developer whose tests pass on one run and fail on the next, and who wants a reliable suite with a known cause for each failure. Never fix a flaky test by guessing: first make it fail on demand, then measure the failure rate before and after.

## Steps

1. Capture the evidence from the first failure: test id, full traceback, seed if the framework prints one, the order tests ran in, and whether CI ran in parallel. A flake you cannot replay is much harder to fix, so save this before rerunning anything.
2. Measure the rate. Run the one test many times in fresh processes (this also exposes state that survives between runs):
   `f=0; for i in $(seq 30); do python3 -m unittest -q test_mod.T.test_x >/dev/null 2>&1 || f=$((f+1)); done; echo "$f/30 failed"`
   Aim for 100+ runs for rare flakes. A 1% flake needs about 300 runs to show up reliably. Record the number; it is your baseline.
3. Vary one factor at a time to find which makes the rate change:
   - Alone vs with the whole file or suite. Fails only in the suite means shared state or ordering.
   - Shuffled order with a printed seed. Use the framework's option if it has one (pytest-randomly, `go test -shuffle=on`, Jest `--randomize`; none run here). Python's unittest has none, so shuffle the test list yourself with `random.Random(seed).shuffle(tests)` and print the seed, so any failing order is replayable.
   - Serial vs parallel, and with other CPU-heavy work running. Load stretches timing gaps and exposes races and sleep-based waits.
   - Fixed seed for every random source (`random.seed`, test-data generators, hash seeds). If a fixed seed makes it always pass or always fail, randomness is the cause.
4. Classify the cause from what step 3 showed:
   - Time: depends on the wall clock, timezone, "now" near a boundary, or elapsed time against a limit.
   - Ordering or shared state: module globals, caches, singletons, files, env vars, database rows left by another test.
   - Network or external service: real HTTP, DNS, ports already in use, third-party rate limits.
   - Concurrency race: threads or async tasks touching data without a lock; result depends on scheduling.
   - Resource leak: unclosed files, sockets, threads or temp dirs from earlier tests exhaust a limit later.
   - Randomness: unseeded random inputs that hit a bad value occasionally.
5. For ordering problems, bisect by subset. Take the failing order from step 3, the victim test, and the tests that ran before it. Run half of them plus the victim; if the victim fails, the polluter is in that half, otherwise in the other half. Repeat until one test remains. Confirm with the pair: `python3 -m unittest test_mod.T.polluter test_mod.T.victim` (unittest runs tests in the order given). Automate the halving if the list is long.
6. Fix the cause, not the symptom:
   - Time: inject a clock (`now=time.time` parameter) and pass a fake that only advances when the test says so.
   - Randomness: pass in a seeded `random.Random(1234)` instead of using the global generator.
   - Waiting: poll a condition with a deadline (a small helper you write, e.g. `wait_until(lambda: result, timeout=2)`), or join the thread or await the task. Do not `sleep(n)` and hope.
   - Shared state: reset in `setUp`, plus `addCleanup` so it also resets on failure; or give each test its own temp dir, database or port 0.
   - Races: fix the production code (lock, queue, atomic operation), not the test. A race the test finds is a real bug.
   - Network: fake at the boundary (local stub server on port 0, recorded response) and keep a few separate integration tests.
   - Leaks: close in cleanup, and join threads you start.
7. Rerun the exact loop from step 2 and compare with the baseline. Done means 0 failures over at least as many runs as it took to see the original failure, in shuffled order too.
8. If you cannot fix it now, quarantine it rather than ignore it (see policy below).

## Quarantine policy

- Quarantine means mark it skipped or run it in a non-blocking job so it cannot fail the build, with a reason string, a ticket link and an owner. Never silently retry-until-green across the whole suite: that hides new real bugs.
- Set an expiry (for example two weeks). At expiry the test is fixed or deleted; a test nobody trusts protects nothing.
- Track the quarantine list in one place and review it weekly. A growing list is a signal to stop feature work on that area.
- Per-test automatic retries are acceptable only for known external-network tests, and the retry count must be reported, not hidden.

## Gotchas

- Bisecting with the process exit code is wrong when the other candidates are themselves flaky: the run fails for the wrong reason and you blame an innocent test. Judge only the victim's own result (in unittest, look for `FAIL: <victim>` or `ERROR: <victim>` in stderr).
- Running the loop in one process hides state that a fresh CI process would not have, and the reverse. Reset or restart between runs to match CI.
- A passing alphabetical order proves nothing. In my demo, the test that passed in default order failed in about half of shuffled runs because another test left data in a shared cache.
- `time.sleep` is coarse and uneven: a 10 ms sleep measured 10.2 to 12.5 ms here, enough to flip a boundary assertion. Never assert on real elapsed time with tight margins.
- Threads that fail inside a worker may not fail the test at all; check that the main thread actually sees the result.
- More CPU load did not change a uniform-random-delay flake much but does change scheduler-sensitive ones. Try it, and do not assume it helps.
- Do not "fix" with a longer sleep. It lowers the rate, keeps the flake, and slows the suite.

## Verify

Keep the loop result for before and after, per test. Example from a six-test demo module, 200 shuffled runs (seed = run index):

- Before: shared-state test failed 97, sleep-based wait 105, thread counter 113, tight time boundary 142, unseeded random 29 times.
- After the fixes above: `200 runs; failures per test: none`.

The fixed sleep-wait alone went from 15 of 30 failures to 0 of 30 in the shell loop. Check that your own before and after numbers show the same drop, and that the fix does not skip the assertion it was meant to protect (break the code on purpose once and confirm the test still fails).

## Related

Use the project's own test runner options first when they exist (pytest, pytest-randomly and pytest-xdist were not installed here; all commands above were run with Python's unittest only).
