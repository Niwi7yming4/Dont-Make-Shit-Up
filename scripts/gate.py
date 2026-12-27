#!/usr/bin/env python3
"""Delivery gate. The contract states conditions; this script measures the evidence.

  gate.py lock                      before work: record contract, sources and baselines
  gate.py run --in A --out B -- CMD run CMD and record what it read and wrote
  gate.py check                     before delivery: measure and decide

Exit codes: 0 pass, 1 fail, 2 usage or invalid contract, 3 unknown.
"""
import argparse
import datetime
import fnmatch
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

import doc_lib
import doc_pages
import kernel_lib as k

STATE = ".dmsu"
EXIT = {"pass": 0, "fail": 1, "unknown": 3}


class Usage(Exception):
    pass


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def inside(base, rel):
    path = (base / rel).resolve()
    if path != base and base not in path.parents:
        raise Usage(f"path leaves the project: {rel}")
    return path


def file_sha(base, rel):
    path = inside(base, rel)
    return sha(path) if path.is_file() else None


def matches(name, patterns):
    return any(fnmatch.fnmatchcase(name, p) for p in patterns)


def read_contract(path):
    try:
        contract = k.load(path)
    except (OSError, ValueError) as exc:
        raise Usage(f"cannot read contract: {exc}")
    errors = k.validate(contract, k.load(k.KERNEL / "schema/contract.schema.json"), "contract")
    if not errors:
        ids = [r["id"] for r in contract["requirements"]]
        if len(ids) != len(set(ids)):
            errors.append("contract: duplicate requirement id")
        errors += [f"contract: {r['id']} needs min or max" for r in contract["requirements"]
                   if r["check"] == "page_count" and "min" not in r and "max" not in r]
    if errors:
        raise Usage("invalid contract: " + "; ".join(errors))
    return contract


# ---- baselines ----
def tree(base, req, contract_path):
    root, out = inside(base, req["root"]), {}
    if not root.is_dir():
        return None
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in (STATE, ".git", "__pycache__")]
        links = [d for d in dirs if (Path(folder) / d).is_symlink()]
        for name in files + links:
            path = Path(folder) / name
            rel = path.relative_to(root).as_posix()
            if path == contract_path or matches(rel, req.get("ignore", [])):
                continue
            out[rel] = "link:" + os.readlink(path) if path.is_symlink() else sha(path)
    return out


def leaves(value, at=""):
    """Flatten JSON. Lists of objects with unique uuid/id are keyed by it, so inserts do not shift."""
    esc = lambda s: str(s).replace("~", "~0").replace("/", "~1")
    if isinstance(value, dict) and value:
        out = {}
        for key, item in value.items():
            out.update(leaves(item, f"{at}/{esc(key)}"))
        return out
    if isinstance(value, list) and value:
        for field in ("uuid", "id"):
            names = [x.get(field) if isinstance(x, dict) else None for x in value]
            if all(isinstance(n, (str, int)) for n in names) and len(set(map(str, names))) == len(names):
                out = {f"{at}/#order": [str(n) for n in names]}
                for name, item in zip(names, value):
                    out.update(leaves(item, f"{at}/{esc(name)}"))
                return out
        out = {}
        for i, item in enumerate(value):
            out.update(leaves(item, f"{at}/{i}"))
        return out
    return {at or "/": value}


def read_leaves(base, rel):
    path = inside(base, rel)
    return leaves(k.load(path)) if path.is_file() else None


def baseline(base, req, contract_path):
    if req["check"] == "source_intact":
        return file_sha(base, req["file"])
    if req["check"] == "file_scope":
        return tree(base, req, contract_path)
    if req["check"] == "json_scope":
        return read_leaves(base, req["file"])
    return None


def lock(contract_path, reason):
    base, contract = contract_path.parent, read_contract(contract_path)
    target = base / STATE / "lock.json"
    history = []
    if target.exists():
        if not reason:
            raise Usage("already locked; use --relock REASON (it will be shown in every report)")
        history = k.load(target).get("relocks", []) + [{"at": now(), "reason": reason}]
    data = {"locked_at": now(), "contract_sha256": sha(contract_path), "relocks": history,
            "baselines": {r["id"]: baseline(base, r, contract_path) for r in contract["requirements"]}}
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    empty = [r["id"] for r in contract["requirements"]
             if r["check"] in ("source_intact", "file_scope", "json_scope") and data["baselines"][r["id"]] is None]
    return {"locked": True, "lock_sha256": sha(target), "missing_at_lock": empty, "relocks": history}


# ---- recorded runs ----
def record(contract_path, inputs, outputs, command):
    base = contract_path.parent
    if not command or not outputs:
        raise Usage("run needs --out FILE and a command after --")
    def stamp(rel):
        path = inside(base, rel)
        return path.stat().st_mtime_ns if path.is_file() else None
    before_in = {f: file_sha(base, f) for f in inputs}
    if None in before_in.values():
        raise Usage(f"missing input: {[f for f, h in before_in.items() if h is None]}")
    before = {f: stamp(f) for f in outputs}
    started = now()
    try:
        code = subprocess.run(command, cwd=base, stdout=sys.stderr).returncode
    except OSError as exc:
        raise Usage(f"cannot start command: {exc}")
    entry = {"run_id": uuid.uuid4().hex, "started": started, "finished": now(), "command": command,
             "exit_code": code, "inputs": before_in,
             "inputs_unchanged": before_in == {f: file_sha(base, f) for f in inputs},
             "outputs": {f: file_sha(base, f) for f in outputs},
             "written": [f for f in outputs if stamp(f) is not None and stamp(f) != before[f]]}
    (base / STATE).mkdir(exist_ok=True)
    with open(base / STATE / "runs.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


# ---- checks: each returns (true | false | null, reason, evidence) ----
def script_of(ch):
    o = ord(ch)
    if 0x2E80 <= o <= 0x9FFF or 0xF900 <= o <= 0xFAFF or 0xFF00 <= o <= 0xFFEF or 0x20000 <= o <= 0x3FFFF:
        return "cjk"
    if ch.isascii() and ch.isalnum() or 0xC0 <= o <= 0x24F:
        return "latin"
    return None


def bare(name):
    return re.sub(r"^[A-Z]{6}\+", "", name or "")


def pdf_font(base, req, _):
    path = inside(base, req["file"])
    if not path.is_file():
        return False, "file does not exist", {}
    if not all(shutil.which(t) for t in ("pdftohtml", "pdffonts")):
        return None, "poppler (pdftohtml, pdffonts) is not installed", {}
    opts = dict(capture_output=True, timeout=300, check=True)
    xml = subprocess.run(["pdftohtml", "-xml", "-i", "-stdout", "-fontfullname", str(path)], **opts).stdout
    listing = subprocess.run(["pdffonts", str(path)], **opts).stdout.decode("utf-8", "replace")
    # pdffonts lists declared resources; pdftohtml says which font each piece of text uses.
    root = ET.fromstring(re.sub(rb"[\x00-\x08\x0b\x0c\x0e-\x1f]", b"", xml))
    family = {f.get("id"): bare(f.get("family")) for f in root.iter("fontspec")}
    used = {}
    for node in root.iter("text"):
        font = family.get(node.get("font"), "")
        for ch in "".join(node.itertext()):
            if not ch.isspace():
                for kind in {"any", script_of(ch)} - {None}:
                    used.setdefault(kind, {}).setdefault(font, 0)
                    used[kind][font] += 1
    embedded = {}
    for line in listing.splitlines()[2:]:
        m = re.match(r"(.*?)\s+(yes|no)\s+(yes|no)\s+(yes|no)\s+\d+\s+\d+\s*$", line)
        if m:
            name = bare(line[:36].strip())
            embedded[name] = embedded.get(name, True) and m.group(2) == "yes"
    evidence = {"characters_by_font": used, "embedded": embedded}
    if not used:
        return None, "no extractable text (scanned or outlined?)", evidence
    unknown = []
    for rule in req["text"]:
        fonts = used.get(rule["script"], {})
        if not fonts:
            unknown.append(f"no {rule['script']} text found")
        wrong = [f for f in fonts if f and not matches(f.lower(), [p.lower() for p in rule["fonts"]])]
        if wrong:
            return False, f"{rule['script']} text uses {sorted(wrong)}, required {rule['fonts']}", evidence
        if "" in fonts:
            unknown.append("some text has no font name")
        for f in fonts:
            hits = [e for n, e in embedded.items() if n == f or (len(n) >= 25 and f.startswith(n))]
            if f and (not hits or not all(hits)):
                unknown.append(f"{f} is not confirmed embedded, so the viewer may substitute it")
    if unknown:
        return None, "; ".join(dict.fromkeys(unknown)), evidence
    return True, "all checked text uses the required embedded fonts", evidence


def page_count(base, req, _):
    path = inside(base, req["file"])
    if not path.is_file():
        return False, "file does not exist", {}
    report, pages, _ = doc_pages.measure(path)
    n, low, high = len(pages), req.get("min", 0), req.get("max", float("inf"))
    evidence = {"page_count": n, "engine": report["engine"], "certainty": report["certainty"]}
    if report["certainty"] != "measured":
        return None, f"{n} page(s) is a LibreOffice estimate; export a PDF from Word and check that file", evidence
    limits = f"min {req.get('min', '-')}, max {req.get('max', '-')}"
    return low <= n <= high, f"{n} physical page(s); {limits}", evidence


def source_intact(base, req, locked):
    current = file_sha(base, req["file"])
    evidence = {"current": current, "locked": locked, "expected": req.get("sha256")}
    if current is None:
        return False, "file does not exist", evidence
    if req.get("sha256") and current != req["sha256"]:
        return False, "differs from the sha256 in the contract", evidence
    if locked is None:
        return None, "was not present when locked, so there is no original to compare", evidence
    if current != locked:
        return False, "changed since lock", evidence
    return True, "bytes unchanged since lock (says nothing about whether the content is true)", evidence


def same_run(base, req, _):
    current = {f: file_sha(base, f) for f in req["outputs"]}
    missing = [f for f, h in current.items() if h is None]
    if missing:
        return False, f"missing outputs {missing}", {"current": current}
    log, runs = base / STATE / "runs.jsonl", []
    if log.is_file():
        runs = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines() if x.strip()]
    makers = {f: [r["run_id"] for r in runs if f in r["written"] and r["outputs"].get(f) == h]
              for f, h in current.items()}
    evidence = {"current": current, "produced_by": makers}
    logged = {f for r in runs for f in r["written"]}
    edited = [f for f in current if f in logged and not makers[f]]
    if edited:
        return False, f"{edited} no longer match any recorded run", evidence
    unseen = [f for f in current if f not in logged]
    if unseen:
        return None, f"no recorded run produced {unseen}", evidence
    shared = [r for r in runs if all(r["run_id"] in ids for ids in makers.values())]
    if not shared:
        return False, "outputs come from different runs", evidence
    inputs = {f: file_sha(base, f) for f in req["inputs"]}
    evidence["inputs"] = inputs
    good = [r for r in shared if r["exit_code"] == 0 and r["inputs_unchanged"]
            and all(h is not None and r["inputs"].get(f) == h for f, h in inputs.items())]
    if good:
        evidence["run_id"] = good[-1]["run_id"]
        return True, "all outputs come from one successful run on the current inputs", evidence
    if any(f not in r["inputs"] for r in shared for f in req["inputs"]):
        return None, "the run did not record every required input", evidence
    return False, "the run failed, or its inputs have changed since", evidence


def scope_verdict(before, after, allowed):
    if before is None:
        return None, "no baseline was recorded at lock", {}
    if after is None:
        return False, "target no longer exists", {}
    changed = sorted(n for n in {**before, **after}
                     if n not in before or n not in after or not k.same(before[n], after[n]))
    outside = [n for n in changed if not matches(n, allowed)]
    evidence = {"changed_count": len(changed), "outside_count": len(outside),
                "changed": changed[:50], "outside": outside[:50]}
    if outside:
        return False, f"{len(outside)} change(s) outside the allowed scope", evidence
    return True, f"{len(changed)} change(s), all inside the allowed scope", evidence


def file_scope(base, req, locked, contract_path):
    return scope_verdict(locked, tree(base, req, contract_path), req["allowed"])


def json_scope(base, req, locked):
    return scope_verdict(locked, read_leaves(base, req["file"]), req["allowed"])


def check(contract_path, expect_lock=None):
    base, contract, logic = contract_path.parent, read_contract(contract_path), k.Logic()
    path, results = base / STATE / "lock.json", []

    def add(name, kind, value, reason, evidence=None):
        results.append({"id": name, "check": kind, "result": logic.event(value),
                        "reason": reason, "evidence": evidence or {}, "_v": value})

    locked, relocks = {}, []
    if not path.is_file():
        add("(lock)", "lock", None, "never locked: conditions could have been changed to fit the result")
    else:
        data = k.load(path)
        locked, relocks = data["baselines"], data["relocks"]
        if data["contract_sha256"] != sha(contract_path):
            add("(lock)", "lock", False, "contract changed since lock")
        elif expect_lock is not None and sha(path) != expect_lock:
            add("(lock)", "lock", False, "lock file is not the expected one")
        else:
            add("(lock)", "lock", True, "contract unchanged since lock")
    checks = {"pdf_font": pdf_font, "source_intact": source_intact, "same_run": same_run,
              "json_scope": json_scope, "page_count": page_count,
              "file_scope": lambda b, r, l: file_scope(b, r, l, contract_path)}
    for req in contract["requirements"]:
        try:
            outcome = checks[req["check"]](base, req, locked.get(req["id"]))
        except (OSError, ValueError, KeyError, ET.ParseError, doc_lib.ToolError, subprocess.SubprocessError) as exc:
            outcome = (None, f"could not measure: {type(exc).__name__}: {exc}", {})
        add(req["id"], req["check"], *outcome)
    value = logic.all(r.pop("_v") for r in results)
    event = logic.event(value)
    return {"verdict": event, "decision": logic.decision(value), "next": k.next_state("check", event),
            "relocks": relocks, "requirements": results}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--contract", default="dmsu.json", help="contract file; its folder is the project")
    sub = p.add_subparsers(dest="action", required=True)
    s = sub.add_parser("lock")
    s.add_argument("--relock", metavar="REASON")
    s = sub.add_parser("run")
    s.add_argument("--in", dest="inputs", action="append", default=[])
    s.add_argument("--out", dest="outputs", action="append", default=[])
    s.add_argument("command", nargs=argparse.REMAINDER)
    s = sub.add_parser("check")
    s.add_argument("--expect-lock", metavar="SHA256")
    a = p.parse_args(argv)
    path = Path(a.contract).resolve()
    try:
        if a.action == "lock":
            result, code = lock(path, a.relock), 0
        elif a.action == "run":
            read_contract(path)
            command = a.command[1:] if a.command[:1] == ["--"] else a.command
            result = record(path, a.inputs, a.outputs, command)
            code = 0 if result["exit_code"] == 0 else 1
        else:
            result = check(path, a.expect_lock)
            code = EXIT[result["verdict"]]
    except (Usage, OSError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    sys.exit(main())
