"""Break the real kernel files one at a time; the checker must notice each break."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import check_kernel  # noqa: E402
import kernel_lib as k  # noqa: E402


class Kernel(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        for d in ("kernel", "fallacies"):
            shutil.copytree(ROOT / d, self.root / d)

    def tearDown(self):
        self.tmp.cleanup()

    def edit(self, name, change):
        path = self.root / "kernel" / name
        data = json.loads(path.read_text(encoding="utf-8"))
        change(data)
        path.write_text(json.dumps(data), encoding="utf-8")

    def edit_ce(self, ident, change):
        path = self.root / "kernel/atomic/counterexamples.jsonl"
        rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]
        change(next(r for r in rows if r["id"] == ident))
        path.write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")

    def broken(self, text):
        errors, _ = check_kernel.check(self.root)
        self.assertTrue(any(text in e for e in errors), errors)

    def test_shipped_kernel_is_consistent(self):
        self.assertEqual(check_kernel.check(ROOT)[0], [])

    def test_v1_contradiction_is_caught(self):
        self.edit("models.json", lambda d: d["vector"]["examples"][0].update(decision="not_established"))
        self.broken("gives not_satisfied")

    def test_wrong_truth_table(self):
        self.edit("atomic/truth-tables.json", lambda d: d["and"][1].__setitem__(2, None))
        self.broken("not strong Kleene AND")

    def test_swapped_labels(self):
        self.edit("atomic/truth-tables.json", lambda d: d["event"].reverse())
        self.broken("event")

    def test_wrong_recompute(self):
        self.edit("models.json", lambda d: d["dependency"].update(recompute=["a"]))
        self.broken("should recompute")

    def test_counterexample_that_refutes_nothing(self):
        self.edit_ce("CE-032", lambda r: r["bindings"].update(b=[1, 2]))
        self.broken("CE-032: not a counterexample")

    def test_unknown_conclusion_is_not_a_counterexample(self):
        self.edit_ce("CE-003", lambda r: r["bindings"].update(rendered=None))
        self.broken("CE-003: not a counterexample")

    def test_old_counterexample_format(self):
        self.edit_ce("CE-002", lambda r: r.update(projection="sum"))
        self.broken("'projection' is not allowed")

    def test_unknown_operator(self):
        self.edit_ce("CE-002", lambda r: r.update(premise=["magic", "$a"]))
        self.broken("unknown operator")

    def test_relation_without_fallacy(self):
        self.edit("atomic/relations.json", lambda d: d["relations"][0].update(id="LF-999"))
        self.broken("LF-999 is not in")

    def test_deliver_without_check(self):
        self.edit("atomic/transitions.json", lambda d: d["edges"].append(
            {"from": "recover", "on": "done", "to": "deliver"}))
        self.broken("deliver must be reachable only")

    def test_ambiguous_transition(self):
        self.edit("atomic/transitions.json", lambda d: d["edges"].append(
            {"from": "check", "on": "fail", "to": "partial"}))
        self.broken("two answers")

    def test_unused_kernel_file(self):
        (self.root / "kernel/extra.json").write_text("{}")
        self.broken("not used by any check")

    def test_typed_equality(self):
        self.assertFalse(k.same(True, 1))

    def test_empty_conditions_are_unknown(self):
        self.assertIsNone(k.Logic().all([]))

    def test_schema_rejects_unsupported_keyword(self):
        with self.assertRaises(ValueError):
            k.validate({}, {"minProperties": 1})


if __name__ == "__main__":
    unittest.main()
