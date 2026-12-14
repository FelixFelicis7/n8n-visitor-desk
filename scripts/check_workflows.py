#!/usr/bin/env python3
"""Checks for the n8n exports in workflows/. Runs in CI on every push and pull request.

- every file is valid JSON that n8n can import
- node names are unique and every connection points at a real node
- workflows are committed inactive
- nothing that looks like an API key or a personal email address is committed
  (the first version of this project leaked a key in an HTTP header)

Run locally with: python3 scripts/check_workflows.py
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent

SECRETS = {
    "OpenAI key": re.compile(r"sk-[A-Za-z0-9_-]{20,}"),
    "Tavily key": re.compile(r"tvly-[A-Za-z0-9_-]{10,}"),
    "Pinecone key": re.compile(r"pcsk_[A-Za-z0-9_]{20,}"),
    "Google API key": re.compile(r"AIza[0-9A-Za-z_-]{30,}"),
    "Bearer token": re.compile(r"Bearer\s+[A-Za-z0-9._-]{16,}"),
}
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
ALLOWED_EMAIL_DOMAINS = ("example", "example.com", "quayline.example")


def check(path: pathlib.Path) -> list[str]:
    text = path.read_text()
    problems = []
    try:
        wf = json.loads(text)
    except json.JSONDecodeError as exc:
        return [f"invalid JSON: {exc}"]

    for field in ("name", "nodes", "connections"):
        if field not in wf:
            problems.append(f"missing {field!r}")
    if wf.get("active"):
        problems.append("committed as active; export it inactive")

    names = [n["name"] for n in wf.get("nodes", [])]
    for dup in sorted({n for n in names if names.count(n) > 1}):
        problems.append(f"duplicate node name {dup!r}")
    for src, kinds in wf.get("connections", {}).items():
        if src not in names:
            problems.append(f"connection from unknown node {src!r}")
        for outputs in kinds.values():
            for targets in outputs:
                for t in targets:
                    if t["node"] not in names:
                        problems.append(f"{src!r} connects to unknown node {t['node']!r}")

    for label, pattern in SECRETS.items():
        if pattern.search(text):
            problems.append(f"looks like it contains a {label}")
    for email in sorted(set(EMAIL.findall(text))):
        if not email.split("@", 1)[1].lower().endswith(ALLOWED_EMAIL_DOMAINS):
            problems.append(f"personal email address committed: {email}")
    return problems


def main() -> int:
    files = sorted((ROOT / "workflows").glob("*.json"))
    if not files:
        print("no workflows found", file=sys.stderr)
        return 1
    failed = False
    for path in files:
        for problem in check(path):
            failed = True
            print(f"{path.relative_to(ROOT)}: {problem}", file=sys.stderr)
    if failed:
        return 1
    print(f"OK: {len(files)} workflows checked")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
