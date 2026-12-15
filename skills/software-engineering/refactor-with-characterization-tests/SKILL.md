---
name: refactor-with-characterization-tests
description: Pin legacy or untested code with characterization (golden-master) tests before refactoring it. Use for "refactor this safely", "no tests, need to change it", "add tests to legacy code", "snapshot test", or when nondeterminism (time, random, ids) makes output hard to assert.
---

# Refactor with characterization tests

For a developer who must change code that has no tests: record what it does today, then restructure in small steps while that record stays green.

## Steps

1. Pick the seam. Test through the narrowest public entry point that still covers the code you will touch (a function, a CLI, an HTTP handler). Do not test private helpers you intend to delete; they are what you are about to change.
2. Make nondeterminism injectable with the smallest possible edit. Add optional parameters that default to the real thing (`now=None`, `new_id=None`; `now = now or time.time`). Production callers stay unchanged, tests pass fixed callables (`now=lambda: 1_700_000_000`). Do the same for random (pass a seeded `random.Random(0)`), environment, and file or network access. This one edit is the only change allowed before the tests exist.
3. Choose inputs that probe behaviour: empty, typical, and each boundary of every branch you can see (for `> 100` try 100 and 100.01; for `>= 10` try 9 and 10). Add any real production input you can obtain. Coverage-driven choice beats volume.
4. Record outputs as a golden file. Run the function over all inputs, write the result as sorted, indented JSON next to the test, and review it by eye once. If a value looks like a bug, still keep it: the test says "what it does", not "what it should do". Note the suspicion in a comment and fix it later as a separate, deliberate change.
5. Compare with one equality assertion against the golden file. Commit the test and the golden file before touching any production code.
6. Refactor in small steps (extract function, rename, inline, replace a loop). Run the tests after every step. If one goes red, revert that step rather than debugging a large diff.
7. Decide per test what to keep. Snapshot a whole structured output when it is large and stable. Use a hand-written assertion when the value is a rule you can state ("bulk lines get 10% off"). Convert important snapshot entries to explicit assertions as you learn the rules.
8. Delete or replace tests when they have done their job. Delete a case when the behaviour is intentionally changed (update the golden file in its own commit, with the reason). Delete a case that pins an accident nobody depends on. Once proper unit tests exist for the new structure, retire the golden master for that part.

## Example excerpt (stdlib `unittest`; shortened, not runnable as shown)

Legacy function with time and id taken from defaults:

```python
def invoice(items, now=None, new_id=None):
    now = now or time.time
    new_id = new_id or (lambda: uuid.uuid4().hex[:8])
    ...  # bulk discount when qty >= 10, minus 5 if total > 100, 20% tax
```

Test:

```python
def run(items):
    return invoice(items, now=lambda: 1700000000.9, new_id=lambda: "ID")

class Golden(unittest.TestCase):
    def test_master(self):
        got = {k: run(v) for k, v in CASES.items()}
        if not GOLDEN.exists():          # first run records current behaviour
            GOLDEN.write_text(json.dumps(got, indent=1, sort_keys=True))
            self.skipTest("recorded")
        self.assertEqual(got, json.loads(GOLDEN.read_text()))
```

First run: `OK (skipped=1)`, second run: `OK`. Then a "tidy" refactor extracted `line_total` and changed `qty >= 10` to `qty > 10`. Result: `FAILED (failures=1)` on `test_master`, because the `bulk` and `edge10` cases changed. Restoring `>=` gave `OK` again. A reader would have approved that diff; only the boundary input caught it.

## Gotchas

- A skipped test shows as `OK (skipped=1)`. The recording run proves nothing, so run twice and make CI fail if the golden file is missing.
- `assertEqual` on a large dict truncates the diff ("Diff is 777 characters long"). Loop over cases with `with self.subTest(case=k)` so each failing case is named.
- Never regenerate the golden file to make a red test green without reading the diff. That turns the test into a rubber stamp.
- Float rounding, dict ordering and timestamps leak into snapshots. Round or format in the test, use `sort_keys=True`, and freeze the clock. Truncating `int(1700000000.9)` to `1700000000` is itself behaviour you just pinned.
- Do not scrub nondeterministic fields after the fact (regex out the id) when you can inject them; scrubbing hides bugs in those fields. Scrub only when the code cannot be changed.
- Snapshots pin accidents as well as intent. Mark suspected bugs so nobody "fixes" them mid-refactor, and so nobody believes they are rules.
- Do not mix a behaviour change with a refactor in one step. If the tests go red you cannot tell which caused it.

## Verify

Mutate the code on purpose: flip one comparison (`>=` to `>`) in the refactored code and run `python3 -m unittest`. It must fail and name a case. Revert and confirm `OK`. If no test fails for a mutation in code you changed, add the input that would.

## Related

- Run only matching tests while iterating: `python3 -m unittest -k bulk`; stop on first failure with `-f`.
