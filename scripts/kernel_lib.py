"""Shared kernel loader: schema subset, three-valued logic, expression evaluator. Stdlib only."""
import base64
import binascii
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KERNEL = ROOT / "kernel"


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def same(a, b):
    """Typed structural equality: true is not 1, and 1 is not 1.0."""
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


# ---- schema (small JSON Schema subset; unsupported keywords are errors, never ignored) ----
TYPES = {"object": lambda v: isinstance(v, dict), "array": lambda v: isinstance(v, list),
         "string": lambda v: isinstance(v, str), "boolean": lambda v: isinstance(v, bool),
         "integer": lambda v: isinstance(v, int) and not isinstance(v, bool)}
KEYWORDS = {"type", "const", "enum", "pattern", "minLength", "minItems", "maxItems", "items",
            "required", "properties", "additionalProperties", "oneOf", "minimum"}


def validate(value, schema, where="$"):
    unknown = set(schema) - KEYWORDS
    if unknown:
        raise ValueError(f"unsupported schema keyword: {sorted(unknown)}")
    if "type" in schema and not TYPES[schema["type"]](value):
        return [f"{where}: expected {schema['type']}"]
    errors = []
    if "const" in schema and not same(value, schema["const"]):
        errors.append(f"{where}: must be {schema['const']!r}")
    if "enum" in schema and not any(same(value, x) for x in schema["enum"]):
        errors.append(f"{where}: must be one of {schema['enum']}")
    if "minimum" in schema and value < schema["minimum"]:
        errors.append(f"{where}: must be at least {schema['minimum']}")
    if isinstance(value, str):
        if "pattern" in schema and not re.search(schema["pattern"], value):
            errors.append(f"{where}: does not match {schema['pattern']}")
        if len(value) < schema.get("minLength", 0):
            errors.append(f"{where}: too short")
    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            errors.append(f"{where}: needs at least {schema['minItems']} item(s)")
        if len(value) > schema.get("maxItems", len(value)):
            errors.append(f"{where}: allows at most {schema['maxItems']} item(s)")
        for i, item in enumerate(value):
            errors += validate(item, schema.get("items", {}), f"{where}[{i}]")
    if isinstance(value, dict):
        props = schema.get("properties", {})
        errors += [f"{where}: missing '{k}'" for k in schema.get("required", []) if k not in value]
        for key, item in value.items():
            if key in props:
                errors += validate(item, props[key], f"{where}.{key}")
            elif schema.get("additionalProperties", True) is False:
                errors.append(f"{where}: field '{key}' is not allowed")
    if "oneOf" in schema:
        results = [validate(value, s, where) for s in schema["oneOf"]]
        if sum(not r for r in results) != 1:
            # Report the branch whose 'check' matches, so the message is useful.
            named = [r for r, s in zip(results, schema["oneOf"]) if isinstance(value, dict)
                     and s.get("properties", {}).get("check", {}).get("const") == value.get("check")]
            errors += named[0] if named and named[0] else [f"{where}: matches no known form"]
    return errors


# ---- three-valued logic, read from the kernel table ----
class Logic:
    def __init__(self, table=None):
        self.t = table or load(KERNEL / "atomic/truth-tables.json")

    def _i(self, v):
        for i, x in enumerate(self.t["values"]):
            if x is v:
                return i
        raise ValueError(f"not a truth value: {v!r}")

    def both(self, a, b):
        return self.t["and"][self._i(a)][self._i(b)]

    def negate(self, a):
        return self.t["not"][self._i(a)]

    def all(self, values):
        values = list(values)
        if not values:
            return None  # no conditions examined is not success
        out = True
        for v in values:
            out = self.both(out, v)
        return out

    def decision(self, v):
        return self.t["decision"][self._i(v)]

    def event(self, v):
        return self.t["event"][self._i(v)]


# ---- expression evaluator for counterexamples: ["op", arg, ...], "$name" reads a binding ----
def _is_base64(s):
    try:
        return base64.b64encode(base64.b64decode(s, validate=True)).decode("ascii") == s
    except (ValueError, binascii.Error):
        return False


def _subset(a, b):
    ka, kb = ({json.dumps(x, sort_keys=True) for x in s} for s in (a, b))
    return ka < kb


OPS = {
    "gt": (2, lambda a, b: a > b), "at": (2, lambda a, b: a[b]), "sha256": (1, lambda s: __import__("hashlib").sha256(s.encode("utf-8")).hexdigest()), "sum": (1, sum), "len": (1, len), "keys": (1, sorted),
    "proper_subset": (2, _subset),
    "member": (2, lambda x, xs: any(same(x, y) for y in xs)),
    "merge": (2, lambda a, b: {**a, **b}),
    "changed_keys": (2, lambda a, b: sorted(k for k in {**a, **b}
                                             if k not in a or k not in b or not same(a[k], b[k]))),
    "is_base64": (1, _is_base64),
}


def evaluate(expr, bindings, logic):
    if isinstance(expr, str) and expr.startswith("$"):
        if expr[1:] not in bindings:
            raise ValueError(f"unbound name {expr}")
        return bindings[expr[1:]]
    if not isinstance(expr, list):
        return expr
    if not expr or not isinstance(expr[0], str):
        raise ValueError("expression must start with an operator name")
    op, args = expr[0], [evaluate(a, bindings, logic) for a in expr[1:]]
    if op == "list":
        return args
    arity = 2 if op == "eq" else 1 if op in ("not", "all") else OPS[op][0] if op in OPS else None
    if arity is None:
        raise ValueError(f"unknown operator {op}")
    if len(args) != arity:
        raise ValueError(f"{op} takes {arity} argument(s)")
    if op == "not":
        return logic.negate(args[0])
    if op == "all":
        return logic.all(args[0])
    if any(a is None for a in args):
        return None  # unknown in, unknown out
    return same(*args) if op == "eq" else OPS[op][1](*args)


# ---- the single state machine ----
def next_state(state, event, machine=None):
    machine = machine or load(KERNEL / "atomic/transitions.json")
    hits = [e["to"] for e in machine["edges"] if e["from"] == state and e["on"] == event]
    if len(hits) != 1:
        raise ValueError(f"{len(hits)} transitions for {state} on {event}")
    return hits[0]
