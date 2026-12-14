#!/usr/bin/env python3
"""Static checks for the n8n workflow exports. Runs in CI on every push.

Checks
- every file is valid JSON with the fields n8n needs to import it
- node names and ids are unique, and every connection points at a real node
- every Execute Workflow node calls a workflow that exists in this repo
- every workflow except the error handler has the error workflow set
- workflows are committed inactive
- credentials use __VD_CRED_*__ placeholders, never real ids
- every __VD_*__ placeholder is documented in .env.example
- nothing that looks like a secret or a personal email address is committed
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORKFLOWS = sorted((ROOT / "workflows").glob("*.json"))
ERROR_WORKFLOW_FILE = "00-error-handler.json"

CONNECTION_TYPES = {
    "main", "ai_languageModel", "ai_embedding", "ai_document", "ai_textSplitter",
    "ai_outputParser", "ai_tool", "ai_memory", "ai_retriever", "ai_vectorStore",
}
SECRET_PATTERNS = {
    "OpenAI key": re.compile(r"sk-[A-Za-z0-9_-]{20,}"),
    "Tavily key": re.compile(r"tvly-[A-Za-z0-9_-]{10,}"),
    "Pinecone key": re.compile(r"pcsk_[A-Za-z0-9_]{20,}"),
    "Google API key": re.compile(r"AIza[0-9A-Za-z_-]{30,}"),
    "Bearer token": re.compile(r"Bearer\s+(?!__VD_)[A-Za-z0-9._-]{16,}"),
    "n8n instance id": re.compile(r'"instanceId"\s*:\s*"[0-9a-f]{32,}"'),
}
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
ALLOWED_EMAIL_DOMAINS = ("example", "example.com", "quayline.example")
PLACEHOLDER = re.compile(r"__(VD_[A-Z0-9_]+)__")


def main() -> int:
    errors: list[str] = []

    def fail(file: str, msg: str) -> None:
        errors.append(f"{file}: {msg}")

    if not WORKFLOWS:
        print("no workflows found", file=sys.stderr)
        return 1

    documented = set(re.findall(r"^(VD_[A-Z0-9_]+)=", (ROOT / ".env.example").read_text(), re.M))

    parsed: dict[str, dict] = {}
    for path in WORKFLOWS:
        text = path.read_text()
        try:
            parsed[path.name] = json.loads(text)
        except json.JSONDecodeError as exc:
            fail(path.name, f"invalid JSON: {exc}")
            continue

        for label, pattern in SECRET_PATTERNS.items():
            if pattern.search(text):
                fail(path.name, f"looks like it contains a {label}")
        for email in set(EMAIL.findall(text)):
            if not email.split("@", 1)[1].lower().endswith(ALLOWED_EMAIL_DOMAINS):
                fail(path.name, f"real-looking email address committed: {email}")
        for key in set(PLACEHOLDER.findall(text)) - documented:
            fail(path.name, f"placeholder {key} is not listed in .env.example")

    workflow_ids = {wf.get("id") for wf in parsed.values()}
    error_wf_id = parsed.get(ERROR_WORKFLOW_FILE, {}).get("id")

    for name, wf in parsed.items():
        for field in ("id", "name", "nodes", "connections", "settings"):
            if field not in wf:
                fail(name, f"missing top-level field {field!r}")
        if wf.get("active"):
            fail(name, "workflow is committed as active; export it inactive")

        nodes = wf.get("nodes", [])
        names = [n["name"] for n in nodes]
        ids = [n["id"] for n in nodes]
        for dup in {n for n in names if names.count(n) > 1}:
            fail(name, f"duplicate node name {dup!r}")
        for dup in {i for i in ids if ids.count(i) > 1}:
            fail(name, f"duplicate node id {dup!r}")

        for src, kinds in wf.get("connections", {}).items():
            if src not in names:
                fail(name, f"connection from unknown node {src!r}")
            for kind, outputs in kinds.items():
                if kind not in CONNECTION_TYPES:
                    fail(name, f"unknown connection type {kind!r} on {src!r}")
                for targets in outputs:
                    for t in targets:
                        if t["node"] not in names:
                            fail(name, f"{src!r} connects to unknown node {t['node']!r}")

        for node in nodes:
            for cred_type, cred in node.get("credentials", {}).items():
                if not PLACEHOLDER.fullmatch(str(cred.get("id", ""))):
                    fail(name, f"node {node['name']!r} has a real {cred_type} credential id; use a __VD_CRED_*__ placeholder")
            if node["type"] == "n8n-nodes-base.executeWorkflow":
                target = node["parameters"].get("workflowId", {})
                target_id = target.get("value") if isinstance(target, dict) else target
                if target_id not in workflow_ids:
                    fail(name, f"node {node['name']!r} calls workflow {target_id!r}, which is not in workflows/")

        if name != ERROR_WORKFLOW_FILE and wf.get("settings", {}).get("errorWorkflow") != error_wf_id:
            fail(name, "settings.errorWorkflow should point at the error handler")

    if errors:
        print("\n".join(errors), file=sys.stderr)
        print(f"\n{len(errors)} problem(s) found", file=sys.stderr)
        return 1
    print(f"OK: {len(parsed)} workflows passed static checks")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
