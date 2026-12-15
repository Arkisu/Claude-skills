#!/usr/bin/env python3
"""Regenerate .claude-plugin/marketplace.json: one plugin per category folder in skills/."""
import json, pathlib
root = pathlib.Path(__file__).parent
PURPOSE = {
    "app-building": "Build and test local desktop apps and music players",
    "backend": "Design, query, migrate and debug backend services",
    "cybersecurity": "Defensive security: secrets, TLS, headers, dependencies, hardening",
    "git": "Git workflows for finding and fixing problems",
    "linux": "Linux administration: services, logs, disks, networking, permissions (checked against docs)",
    "windows": "Windows administration and PowerShell: scheduling, packages, event logs, networking (checked against docs)",
    "macos": "Mac command-line tools: scripting, search, signing, scheduling, power",
    "software-engineering": "Everyday engineering practice: refactoring, upgrades, releases, testing",
}
plugins = []
for cat in sorted(p for p in (root / "skills").iterdir() if p.is_dir()):
    skills = sorted(p.parent.name for p in cat.glob("*/SKILL.md"))
    if skills:
        plugins.append({"name": cat.name, "description": PURPOSE.get(cat.name, cat.name),
                        "source": "./", "strict": False,
                        "skills": ["./skills/%s/%s" % (cat.name, s) for s in skills]})
data = {"name": "arkisu-skills", "owner": {"name": "Arkisu"},
        "metadata": {"description": "Concise, tested skills for Claude Code", "version": "1.1.0"},
        "plugins": plugins}
out = root / ".claude-plugin"; out.mkdir(exist_ok=True)
(out / "marketplace.json").write_text(json.dumps(data, indent=2) + "\n")
print({p["name"]: len(p["skills"]) for p in plugins})
