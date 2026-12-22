#!/usr/bin/env python3
"""Check that kernel/ agrees with itself. Exit 0 if consistent, 1 if not."""
import json
import sys
from pathlib import Path

import kernel_lib as k

KNOWN = {"README.md", "models.json", "atomic/README.md", "atomic/relations.json",
         "atomic/counterexamples.jsonl", "atomic/truth-tables.json", "atomic/transitions.json",
         "schema/relations.schema.json", "schema/counterexample.schema.json",
         "schema/contract.schema.json", "schema/models.schema.json"}


def check(root=k.ROOT):
    kernel, errors = Path(root) / "kernel", []
    schema = lambda name: k.load(kernel / f"schema/{name}.schema.json")

    # A kernel file that no program reads is just prose with brackets.
    for path in kernel.rglob("*"):
        rel = path.relative_to(kernel).as_posix()
        if path.is_file() and rel not in KNOWN:
            errors.append(f"kernel/{rel}: not used by any check")

    # Truth tables: compare with the definition (false dominates, then null).
    table = k.load(kernel / "atomic/truth-tables.json")
    values = table["values"]
    if not k.same(values, [True, False, None]):
        errors.append("truth-tables: values must be [true, false, null]")
        return errors, []
    want = [[False if a is False or b is False else None if a is None or b is None else True
             for b in values] for a in values]
    if not k.same(table["and"], want):
        errors.append("truth-tables: 'and' is not strong Kleene AND")
    if not k.same(table["not"], [False, True, None]):
        errors.append("truth-tables: 'not' is wrong")
    if table["decision"] != ["satisfied", "not_satisfied", "not_established"]:
        errors.append("truth-tables: 'decision' labels are wrong or out of order")
    if table["event"] != ["pass", "fail", "unknown"]:
        errors.append("truth-tables: 'event' labels are wrong or out of order")
    if errors:
        return errors, []
    logic = k.Logic(table)

    # Models: recompute every stated answer.
    models = k.load(kernel / "models.json")
    bad = k.validate(models, schema("models"), "models")
    errors += bad
    if not bad:
        vec = models["vector"]
        missing = [a for a in vec["hard_axes"] if a not in vec["axes"]]
        if missing:
            errors.append(f"models.vector: unknown hard axes {missing}")
        else:
            for ex in vec["examples"]:
                if len(ex["candidate"]) != len(vec["axes"]):
                    errors.append(f"models.vector: {ex['candidate']} does not fit the axes")
                    continue
                row = dict(zip(vec["axes"], ex["candidate"]))
                got = logic.decision(logic.all(row[a] for a in vec["hard_axes"]))
                if got != ex["decision"]:
                    errors.append(f"models.vector: {json.dumps(ex['candidate'])} gives {got}, "
                                  f"file says {ex['decision']}")
        dep = models["dependency"]
        dirty = set(dep["invalidated"])
        while True:
            more = {b for a, b in dep["edges"] if a in dirty} - dirty
            if not more:
                break
            dirty |= more
        nodes = {n for e in dep["edges"] for n in e} | dirty
        if set(dep["recompute"]) != dirty or set(dep["preserve"]) != nodes - dirty:
            errors.append(f"models.dependency: should recompute {sorted(dirty)}, "
                          f"preserve {sorted(nodes - dirty)}")

    # Relations and the counterexamples that back them.
    relations = k.load(kernel / "atomic/relations.json")
    bad = k.validate(relations, schema("relations"), "relations")
    errors += bad
    ids = [] if bad else [r["id"] for r in relations["relations"]]
    if len(ids) != len(set(ids)):
        errors.append("relations: duplicate id")
    index = {e["id"]: e for e in k.load(Path(root) / "fallacies/index.json")["entries"]}
    errors += [f"relations: {i} is not in fallacies/index.json" for i in ids if i not in index]
    errors += [f"index: {i} points to missing {e['path']}" for i, e in index.items()
               if not (Path(root) / e["path"]).is_file()]
    ce_schema, seen, covered = schema("counterexample"), set(), set()
    text = (kernel / "atomic/counterexamples.jsonl").read_text(encoding="utf-8")
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            ce = json.loads(line)
        except ValueError as exc:
            errors.append(f"counterexamples line {n}: {exc}")
            continue
        bad = k.validate(ce, ce_schema, f"counterexamples line {n}")
        if bad:
            errors += bad
            continue
        if ce["id"] in seen:
            errors.append(f"{ce['id']}: duplicate id")
        seen.add(ce["id"])
        if ce["relation"] not in ids:
            errors.append(f"{ce['id']}: unknown relation {ce['relation']}")
        try:
            premise = k.evaluate(ce["premise"], ce["bindings"], logic)
            conclusion = k.evaluate(ce["conclusion"], ce["bindings"], logic)
        except (ValueError, TypeError, AttributeError) as exc:
            errors.append(f"{ce['id']}: {exc}")
            continue
        # A counterexample needs a true premise and a false conclusion. Unknown refutes nothing.
        if premise is not True or conclusion is not False:
            errors.append(f"{ce['id']}: not a counterexample "
                          f"(premise={json.dumps(premise)}, conclusion={json.dumps(conclusion)})")
        else:
            covered.add(ce["relation"])

    # One state machine; delivery only after a passed check.
    m = k.load(kernel / "atomic/transitions.json")
    edges, keys = m["edges"], [(e["from"], e["on"]) for e in m["edges"]]
    states = {m["initial"]} | {s for e in edges for s in (e["from"], e["to"])}
    if len(keys) != len(set(keys)):
        errors.append("transitions: one state has two answers to the same event")
    reached = {m["initial"]}
    while True:
        more = {e["to"] for e in edges if e["from"] in reached} - reached
        if not more:
            break
        reached |= more
    if states - reached:
        errors.append(f"transitions: unreachable {sorted(states - reached)}")
    ends = states - {e["from"] for e in edges}
    if ends != set(m["terminal"]):
        errors.append(f"transitions: dead ends {sorted(ends)} differ from terminal")
    if [(e["from"], e["on"]) for e in edges if e["to"] == "deliver"] != [("check", "pass")]:
        errors.append("transitions: deliver must be reachable only from check on pass")
    for event in table["event"]:
        if ("check", event) not in keys:
            errors.append(f"transitions: check has no answer to '{event}'")
    return errors, [i for i in ids if i not in covered]


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    try:
        problems, uncovered = check()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        problems, uncovered = [f"kernel unreadable: {type(exc).__name__}: {exc}"], []
    print(json.dumps({"consistent": not problems, "errors": problems,
                      "relations_without_counterexample": uncovered}, ensure_ascii=False, indent=2))
    sys.exit(1 if problems else 0)
