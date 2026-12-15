#!/usr/bin/env python3
"""Check every skills/*/SKILL.md: frontmatter, name, description, length, private data."""
import pathlib, re, sys
bad = 0
for f in sorted(pathlib.Path(__file__).parent.glob("skills/*/*/SKILL.md")):
    t = f.read_text(); errs = []
    m = re.match(r"^---\n(.*?)\n---\n", t, re.S)
    if not m: errs.append("no frontmatter")
    else:
        kv = dict(re.findall(r"^([\w-]+):\s*(.*)$", m.group(1), re.M))
        if set(kv) != {"name", "description"}: errs.append("frontmatter keys %s" % sorted(kv))
        if kv.get("name") != f.parent.name or not re.fullmatch(r"[a-z0-9-]{1,64}", kv.get("name", "")): errs.append("bad name")
        if not 40 <= len(kv.get("description", "")) <= 450: errs.append("description length %d" % len(kv.get("description", "")))
    if t.count("\n") > 125: errs.append("over 125 lines")
    for sec in ("## Steps", "## Gotchas", "## Verify"):
        if sec not in t and f.parent.parent.name != "app-building": errs.append("missing " + sec)
    if f.parent.parent.name in ("linux", "windows") and not re.search(r"not run on", t): errs.append("missing not-run-on line")
    if re.search(r"/Users/(?!YOU/)|@(?!example\.com)[a-z0-9.-]+\.(com|org|net)\b", t, re.I): errs.append("private data")
    print(("FAIL " if errs else "ok   ") + f.parent.name, "; ".join(errs)); bad += bool(errs)
sys.exit(bad > 0)
