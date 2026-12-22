#!/usr/bin/env python3
"""Claude Code Stop hook: hold the end of a turn while the delivery gate is not passed.

Claude Code treats exit 2 as "block" and other non-zero codes as non-blocking,
so gate.py's own exit codes must be translated here.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

GATE = Path(__file__).resolve().parent.parent / "scripts/gate.py"


def main():
    try:
        event = json.load(sys.stdin)
    except ValueError:
        event = {}
    project = Path(os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd") or ".")
    contract = project / "dmsu.json"
    if not contract.is_file():
        return 0  # no contract, no gate
    done = subprocess.run([sys.executable, str(GATE), "--contract", str(contract), "check"],
                          capture_output=True, text=True, encoding="utf-8")
    if done.returncode == 0:
        return 0
    try:
        report = json.loads(done.stdout)
        lines = [report["error"]] if "error" in report else [
            f"{r['id']}: {r['result']} - {r['reason']}"
            for r in report["requirements"] if r["result"] != "pass"]
    except (ValueError, KeyError):
        lines = [done.stderr.strip()[-500:] or "gate crashed"]
    text = "Delivery gate not passed:\n" + "\n".join(lines)
    if event.get("stop_hook_active"):
        # Already sent back once. Do not loop forever; tell the user instead.
        print(json.dumps({"systemMessage": text}, ensure_ascii=False))
        return 0
    print(text + "\nFix it, or deliver as partial and state these limits. Do not edit the contract or lock to pass.",
          file=sys.stderr)
    return 2


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    sys.exit(main())
