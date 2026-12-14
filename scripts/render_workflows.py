#!/usr/bin/env python3
"""Fill the __VD_*__ placeholders in workflows/*.json with values from .env.

The committed workflow files hold no account-specific ids. This script writes
import-ready copies to build/workflows/, which is git-ignored.

    python3 scripts/render_workflows.py            # reads .env
    python3 scripts/render_workflows.py --env-file .env.staging
"""
from __future__ import annotations

import argparse
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
TOKEN = re.compile(r"__(VD_[A-Z0-9_]+)__")


def read_env(path: pathlib.Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for line_no, raw in enumerate(path.read_text().splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            sys.exit(f"{path}:{line_no}: expected KEY=value")
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--env-file", default=str(ROOT / ".env"))
    parser.add_argument("--out", default=str(ROOT / "build" / "workflows"))
    args = parser.parse_args()

    env_path = pathlib.Path(args.env_file)
    if not env_path.exists():
        sys.exit(f"{env_path} not found. Copy .env.example to .env and fill it in.")
    env = read_env(env_path)

    out_dir = pathlib.Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    missing: dict[str, set[str]] = {}
    for src in sorted((ROOT / "workflows").glob("*.json")):
        text = src.read_text()

        def fill(match: re.Match[str]) -> str:
            key = match.group(1)
            value = env.get(key, "")
            if not value:
                missing.setdefault(key, set()).add(src.name)
                return match.group(0)
            return value

        (out_dir / src.name).write_text(TOKEN.sub(fill, text))

    if missing:
        for key, files in sorted(missing.items()):
            print(f"missing {key} (used in {', '.join(sorted(files))})", file=sys.stderr)
        print("Fill these in .env, then run again.", file=sys.stderr)
        return 1

    print(f"Rendered workflows to {out_dir.relative_to(ROOT) if out_dir.is_relative_to(ROOT) else out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
