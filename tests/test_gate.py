"""Run the real gate on real files. Every case tries to pass with something wrong."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GATE, HOOK = ROOT / "scripts/gate.py", ROOT / "hooks/stop_gate.py"
WRITE = "import sys,pathlib,random;[pathlib.Path(p).write_text(str(random.random())) for p in sys.argv[1:]]"


def pdf(parts, unused=(), text_hidden=False):
    """Minimal PDF. parts: [(base font, text)]; unused fonts are declared but never drawn."""
    names = [p[0] for p in parts] + list(unused)
    draw = "BT " + ("3 Tr " if text_hidden else "") + " ".join(
        f"/F{i} 12 Tf 1 0 0 1 50 {700 - 30 * i} Tm ({t}) Tj" for i, (_, t) in enumerate(parts)) + " ET"
    fonts = " ".join(f"/F{i} {5 + i} 0 R" for i in range(len(names)))
    objs = ["<</Type/Catalog/Pages 2 0 R>>", "<</Type/Pages/Kids[3 0 R]/Count 1>>",
            f"<</Type/Page/Parent 2 0 R/MediaBox[0 0 600 800]/Contents 4 0 R/Resources<</Font<<{fonts}>>>>>>",
            f"<</Length {len(draw)}>>stream\n{draw}\nendstream"]
    objs += [f"<</Type/Font/Subtype/Type1/BaseFont/{n}>>" for n in names]
    out, at = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        at.append(len(out))
        out += f"{i} 0 obj{o}endobj\n".encode()
    start = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{a:010d} 00000 n \n".encode() for a in at)
    return out + f"trailer<</Size {len(objs) + 1}/Root 1 0 R>>\nstartxref\n{start}\n%%EOF".encode()


class Gate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, name, text):
        path = self.dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text) if isinstance(text, bytes) else path.write_text(text, encoding="utf-8")

    def contract(self, *reqs):
        self.put("dmsu.json", json.dumps({"schema_version": 1, "requirements": [
            {"id": f"r{i}", **r} for i, r in enumerate(reqs)]}))

    def gate(self, *args):
        p = subprocess.run([sys.executable, str(GATE), "--contract", str(self.dir / "dmsu.json"), *args],
                           capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(p.stderr, "")
        return p.returncode, json.loads(p.stdout)

    def expect(self, code, text=""):
        got, report = self.gate("check")
        self.assertEqual(got, code, report)
        self.assertIn(text, json.dumps(report, ensure_ascii=False))
        return report

    # contract
    def test_ai_cannot_supply_evidence(self):
        for field in ("rendered", "result", "passed"):
            self.contract({"check": "source_intact", "file": "a", field: True})
            self.assertIn(f"'{field}' is not allowed", self.gate("check")[1]["error"])
            self.assertEqual(self.gate("check")[0], 2)

    def test_empty_contract(self):
        self.contract()
        self.assertEqual(self.gate("check")[0], 2)

    def test_path_escape(self):
        self.contract({"check": "source_intact", "file": "../x"})
        self.assertEqual(self.gate("lock")[0], 2)

    def test_never_locked_is_unknown(self):
        self.put("a", "1")
        self.contract({"check": "source_intact", "file": "a"})
        self.expect(3, "never locked")

    def test_moved_goalposts(self):
        self.put("a", "1")
        self.contract({"check": "source_intact", "file": "a"})
        self.gate("lock")
        self.put("b", "1")
        self.contract({"check": "source_intact", "file": "b"})
        self.expect(1, "contract changed since lock")

    def test_relock_needs_reason_and_is_reported(self):
        self.put("a", "1")
        self.contract({"check": "source_intact", "file": "a"})
        old = self.gate("lock")[1]["lock_sha256"]
        self.assertEqual(self.gate("check", "--expect-lock", old)[0], 0)
        self.assertEqual(self.gate("check", "--expect-lock", "")[0], 1)  # unset CI variable
        self.assertEqual(self.gate("lock")[0], 2)
        self.put("a", "2")
        self.gate("lock", "--relock", "user changed scope")
        self.expect(0, "user changed scope")
        self.assertEqual(self.gate("check", "--expect-lock", old)[0], 1)

    # source
    def test_source(self):
        self.put("a", "1")
        self.contract({"check": "source_intact", "file": "a"})
        self.gate("lock")
        self.assertEqual(self.expect(0)["next"], "deliver")
        self.put("a", "2")
        self.assertEqual(self.expect(1, "changed since lock")["next"], "diagnose")

    def test_source_that_appeared_later(self):
        self.contract({"check": "source_intact", "file": "a"})
        self.gate("lock")
        self.put("a", "made up")
        self.expect(3, "no original to compare")

    # runs
    def runs(self):
        self.put("in", "x")
        self.contract({"check": "same_run", "inputs": ["in"], "outputs": ["graph", "layout"]})
        self.gate("lock")

    def run_cmd(self, outs, code=WRITE, extra=()):
        flags = [x for o in outs for x in ("--out", o)]
        return self.gate("run", "--in", "in", *flags, "--", sys.executable, "-c", code, *outs, *extra)

    def test_same_run(self):
        self.runs()
        self.assertEqual(self.run_cmd(["graph", "layout"])[0], 0)
        self.expect(0, "one successful run")

    def test_spiral_mixed_runs(self):
        self.runs()
        self.run_cmd(["graph", "layout"])
        self.run_cmd(["graph"])
        self.expect(1, "different runs")

    def test_hand_edited_output(self):
        self.runs()
        self.run_cmd(["graph", "layout"])
        self.put("graph", "0")
        self.expect(1, "no longer match")

    def test_unrecorded_output(self):
        self.runs()
        self.put("graph", "1")
        self.put("layout", "1")
        self.expect(3, "no recorded run")

    def test_run_that_wrote_nothing_gets_no_credit(self):
        self.runs()
        self.put("graph", "1")
        self.put("layout", "1")
        self.run_cmd(["graph", "layout"], "pass")
        self.expect(3, "no recorded run")

    def test_input_changed_after_run(self):
        self.runs()
        self.run_cmd(["graph", "layout"])
        self.put("in", "y")
        self.expect(1, "inputs have changed")

    def test_failed_run(self):
        self.runs()
        self.run_cmd(["graph", "layout"], WRITE + ";sys.exit(4)")
        self.expect(1, "run failed")

    # scope
    def test_file_scope(self):
        self.put("src/hair/a", "1")
        self.put("src/hand/b", "1")
        self.contract({"check": "file_scope", "root": "src", "allowed": ["hair/*"]})
        self.gate("lock")
        self.put("src/hair/a", "2")
        self.expect(0, "1 change")
        self.put("src/hand/b", "2")
        self.expect(1, "hand/b")

    def test_deleted_and_added_files_count(self):
        self.put("src/hand", "1")
        self.contract({"check": "file_scope", "root": "src", "allowed": []})
        self.gate("lock")
        self.put("src/new", "1")
        (self.dir / "src/hand").unlink()
        self.assertEqual(self.expect(1)["requirements"][1]["evidence"]["outside"], ["hand", "new"])

    def test_json_scope_inside_one_model(self):
        cubes = [{"uuid": "hair", "to": [1, 2]}, {"uuid": "hand", "to": [3, 4]}]
        self.put("m.bbmodel", json.dumps({"elements": cubes}))
        self.contract({"check": "json_scope", "file": "m.bbmodel",
                       "allowed": ["/elements/hair*", "/elements/#order"]})
        self.gate("lock")
        cubes[0]["to"] = [9, 9]
        cubes.insert(0, {"uuid": "hair2", "to": [0, 0]})
        self.put("m.bbmodel", json.dumps({"elements": cubes}, indent=2))
        self.expect(0)
        cubes[2]["to"] = [3, 5]
        self.put("m.bbmodel", json.dumps({"elements": cubes}))
        self.expect(1, "/elements/hand/to/1")

    # fonts
    def fonts(self, data, script="latin", want="Courier"):
        self.put("o.pdf", data)
        self.contract({"check": "pdf_font", "file": "o.pdf", "text": [{"script": script, "fonts": [want]}]})
        self.gate("lock")

    poppler = unittest.skipUnless(shutil.which("pdftohtml") and shutil.which("pdffonts"), "needs poppler")

    @poppler
    def test_wrong_font(self):
        self.fonts(pdf([("Helvetica", "abc")]))
        self.expect(1, "Helvetica")

    @poppler
    def test_declared_but_unused_font_does_not_pass(self):
        self.fonts(pdf([("Helvetica", "abc")], unused=["Courier"]))
        self.expect(1, "Helvetica")

    @poppler
    def test_partial_fallback(self):
        self.fonts(pdf([("Courier", "abc"), ("Helvetica", "d")]))
        self.expect(1, "Helvetica")

    @poppler
    def test_not_embedded_is_unknown(self):
        self.fonts(pdf([("Courier", "abc")]))
        self.expect(3, "not confirmed embedded")

    @poppler
    def test_no_such_script_is_unknown(self):
        self.fonts(pdf([("Courier", "abc")]), script="cjk")
        self.expect(3, "no cjk text")

    @poppler
    def test_hidden_text_is_not_evidence(self):
        self.fonts(pdf([("Courier", "abc")], text_hidden=True))
        self.expect(3, "no extractable text")

    @poppler
    def test_broken_pdf_is_unknown(self):
        self.fonts(b"not a pdf")
        self.expect(3)

    def test_missing_pdf_fails(self):
        self.contract({"check": "pdf_font", "file": "o.pdf", "text": [{"script": "any", "fonts": ["X"]}]})
        self.gate("lock")
        self.expect(1, "does not exist")

    # page count
    @poppler
    def test_page_count(self):
        self.put("o.pdf", pdf([("Courier", "abc")]))
        self.contract({"check": "page_count", "file": "o.pdf", "max": 1})
        self.gate("lock")
        self.expect(0, "1 physical page")
        self.contract({"check": "page_count", "file": "o.pdf", "min": 2})
        self.gate("lock", "--relock", "test")
        self.expect(1, "1 physical page")

    def test_page_count_needs_a_limit(self):
        self.contract({"check": "page_count", "file": "o.pdf"})
        self.assertIn("needs min or max", self.gate("check")[1]["error"])

    @unittest.skipUnless(shutil.which("soffice"), "needs LibreOffice")
    def test_docx_estimate_is_not_a_pass(self):
        from test_docs import docx
        self.put("o.docx", docx("<w:p><w:r><w:t>hi</w:t></w:r></w:p>"))
        self.contract({"check": "page_count", "file": "o.docx", "max": 5})
        self.gate("lock")
        if os.name != "nt":
            self.expect(3, "estimate")

    # hook
    def hook(self, **event):
        return subprocess.run([sys.executable, str(HOOK)], input=json.dumps(event), capture_output=True,
                              text=True, encoding="utf-8", env={**os.environ, "CLAUDE_PROJECT_DIR": str(self.dir)})

    def test_hook(self):
        self.assertEqual(self.hook().returncode, 0)  # no contract
        self.put("a", "1")
        self.contract({"check": "source_intact", "file": "a"})
        self.gate("lock")
        self.assertEqual(self.hook().returncode, 0)
        self.put("a", "2")
        first = self.hook()
        self.assertEqual(first.returncode, 2)
        self.assertIn("changed since lock", first.stderr)
        again = self.hook(stop_hook_active=True)
        self.assertEqual(again.returncode, 0)
        self.assertIn("changed since lock", json.loads(again.stdout)["systemMessage"])


if __name__ == "__main__":
    unittest.main()
