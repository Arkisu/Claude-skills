---
name: profile-before-optimizing
description: Find why code is slow by measuring, not guessing. Use for "this script is slow", "how do I profile", "what should I optimize", cProfile/pstats, timeit, hyperfine, node --cpu-prof, or before any speed-up. Covers baselines, reading a profile, fixing only the top item, and re-measuring.
---

# Profile before optimizing

For a developer with slow code who is tempted to guess: measure where the time goes, fix the single biggest cost, and prove it got faster.

## Steps

1. Get a wall-time baseline for the whole program, run 3 times. Single runs lie; the first often pays for cold caches.
   - `time python3 slow.py` (zsh builtin), or `/usr/bin/time -p python3 slow.py` for plain `real/user/sys` lines.
   - `hyperfine 'python3 slow.py'` does warm-up and repeats for you (not run here: not installed; `brew install hyperfine`, flags `--warmup N` and `--runs N`).
   - Write the number down. Example script: 60,000 log lines, `real 2.25` on all three runs.
2. Profile the real workload, not a toy input. Complexity bugs only show at realistic size (at 4,000 rows the same script took 0.03 s and nothing stood out).
   - Python: `python3 -m cProfile -o out.prof slow.py`
   - Node (if installed): `node --cpu-prof --cpu-prof-dir=prof t.js` writes a `.cpuprofile` file. Open it in Chrome DevTools (Performance tab, Load profile) or VS Code. Reading it is the same idea as below.
3. Read the profile twice, sorted two ways:
   ```
   python3 -c "import pstats; pstats.Stats('out.prof').sort_stats('cumulative').print_stats(8)"
   python3 -c "import pstats; pstats.Stats('out.prof').sort_stats('tottime').print_stats(4)"
   ```
   - `cumulative` (cumtime) includes everything a function calls. Use it top-down to find which branch of the program owns the time (`main` 2.265 s).
   - `tottime` is the function's own time, excluding callees. Use it to find the actual hot spot (`unique_users` 2.216 s, about 98%).
   - A function with high cumtime but low tottime is just a caller; keep descending. A function with high tottime is where the work really is.
4. Fix only the top item. Here `unique_users` did `if r not in seen` on a list, which scans the list every time: O(n^2). Replace with `list(dict.fromkeys(rows))` (O(n), keeps order). Do not touch anything else in the same commit, or you cannot tell which change helped.
5. Re-measure with the same command and input as step 1: `real 2.25` became `real 0.03`, about 75x faster. Then re-profile: the profile reshuffles and a new top item appears (`parse`, 0.036 s cumulative).
6. Stop when the remaining top item is not worth it. Here the whole program is now 0.05 s under cProfile; a further tweak is optional.
7. For small constant-factor changes use `timeit`, which repeats and picks the best run:
   `python3 -m timeit -r 5 -n 20 -s "import slow" "slow.main()"` gave 21.1 ms per loop. Hoisting `re.compile(...)` out of `parse` to a module constant gave 17 ms. About 20% for a one-line change is real but tiny next to the 75x from the algorithm.

## Algorithmic vs constant-factor

- Algorithmic win: the work grows slower as input grows (list scan to hash lookup, nested loop to a dict index, repeated query to one batched query). It gives 10x to 1000x and gets better with size. Look for it first when the top item is a loop over a growing collection.
- Constant-factor win: same work, cheaper per step (hoisting a compile, caching, a faster library call). It gives 10% to 3x. Do it only after the algorithm is sound.
- My initial guess for this script was the regex (it looks expensive). The profile showed regex handling was under 2% of the time. That is why you measure.

## Gotchas

- cProfile adds overhead per function call, so tiny functions called millions of times look worse than they are. Trust the ranking more than the absolute seconds, and confirm with wall time.
- Compare like with like: same input, same machine state, nothing else heavy running (close builds, browsers). Take the best or median of repeats, not the first run.
- `timeit` disables garbage collection by default and times a snippet in isolation; good for micro-comparisons, wrong for judging a whole program. Use wall time for that.
- Do not optimize code the profile does not list. If the top item is I/O (network, disk, database), CPU tricks will not help; reduce calls or batch them.
- `sort_stats('cumulative')` puts `exec`/`<module>` at the top; that is expected, skip to the first line of your own code.
- Profile files and `prof/` directories are scratch output; do not commit them.

## Verify

- Baseline and after numbers use the same command and input, run at least 3 times each, and the output of the program is unchanged (`20000` both before and after here).
- The second profile no longer has the old top item near the top.
- Keep the script's result check (an assert or printed value) so a faster but wrong change is caught.

## Related

- Python docs: `cProfile` and `pstats` modules, `timeit` module.
- Node docs: CLI option `--cpu-prof`.
