"""Documents whose file properties lie, or that look finished and are not."""
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
import doc_pages  # noqa: E402
import text_count  # noqa: E402

NS = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"')
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml"


def field(instr, shown):
    c = '<w:r><w:fldChar w:fldCharType="%s"/></w:r>'
    return (c % "begin" + f'<w:r><w:instrText xml:space="preserve"> {instr} </w:instrText></w:r>'
            + c % "separate" + f"<w:r><w:t>{shown}</w:t></w:r>" + c % "end")


def para(text, before=""):
    return f"<w:p>{before}<w:r><w:t>{text}</w:t></w:r></w:p>"


def docx(body, footer="", pages=None):
    files = {
        "[Content_Types].xml": '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        f'<Override PartName="/word/document.xml" ContentType="{TYPE}.document.main+xml"/>'
        f'<Override PartName="/word/footer1.xml" ContentType="{TYPE}.footer+xml"/></Types>',
        "_rels/.rels": '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f'<Relationship Id="r1" Type="{REL}/officeDocument" Target="word/document.xml"/></Relationships>',
        "word/_rels/document.xml.rels":
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f'<Relationship Id="f1" Type="{REL}/footer" Target="footer1.xml"/></Relationships>',
        "word/document.xml": f"<w:document {NS}><w:body>{body}</w:body></w:document>",
        "word/footer1.xml": f"<w:ftr {NS}><w:p>{footer}</w:p></w:ftr>"}
    if pages is not None:
        files["docProps/app.xml"] = ('<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/'
                                     f'extended-properties"><Pages>{pages}</Pages></Properties>')
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return out.getvalue()


BREAK = '<w:p><w:r><w:br w:type="page"/></w:r></w:p>'
MARK = '<w:bookmarkStart w:id="1" w:name="_Toc1"/>'
SECTION = ('<w:sectPr><w:footerReference w:type="default" r:id="f1"/><w:pgSz w:w="11906" w:h="16838"/>'
           '<w:pgNumType w:start="5"/></w:sectPr>')


class Docs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "測試 file.docx"

    def tearDown(self):
        self.tmp.cleanup()

    def tool(self, name, *args):
        p = subprocess.run([sys.executable, str(SCRIPTS / name), str(self.path), *args],
                           capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(p.stderr, "")
        return p.returncode, json.loads(p.stdout)

    layout = unittest.skipUnless(shutil.which("soffice") and shutil.which("pdftotext"), "needs LibreOffice, poppler")

    @layout
    def test_pages(self):
        toc = f"<w:p><w:r><w:t>Chapter</w:t></w:r>{field('PAGEREF _Toc1', '1')}</w:p>"
        self.path.write_bytes(docx(toc + BREAK + para("two") + BREAK + para("Chapter", MARK) + SECTION,
                                   field("PAGE", "99"), pages=1))
        before = self.path.read_bytes()
        code, r = self.tool("doc_pages.py", "--find", "Chapter")
        self.assertEqual((code, r["page_count"], r["saved_in_file"]["pages"]), (0, 3, 1))
        self.assertEqual(r["printed_numbers"], {"1": "5", "2": "6", "3": "7"})
        self.assertTrue(any("cache" in n for n in r["notes"]))
        ref = r["page_references"][0]
        self.assertEqual((ref["physical_page"], ref["printed_number"], ref["matches"]), (3, "7", False))
        self.assertEqual([x["physical_page"] for x in r["find"]["Chapter"]], [1, 3])
        self.assertEqual(self.path.read_bytes(), before)

    @layout
    def test_typed_number_is_not_a_page_number(self):
        self.path.write_bytes(docx(para("one") + SECTION, "<w:r><w:t>42</w:t></w:r>"))
        r = self.tool("doc_pages.py")[1]
        self.assertEqual(r["printed_numbers"], {"1": None})
        self.assertTrue(any("no plain PAGE field" in n for n in r["notes"]))

    def test_formula_field_is_reported_not_guessed(self):
        inner = field("PAGE", "3")
        xml = (f'<w:ftr {NS}><w:p><w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText>= </w:instrText></w:r>'
               f'{inner}<w:r><w:instrText> - 1</w:instrText></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r></w:p></w:ftr>')
        m = doc_pages.Marker(xml.encode(), pages=True)
        self.assertEqual((m.nested, m.inserts), (1, []))

    def test_simple_field(self):
        xml = f'<w:ftr {NS}><w:p><w:fldSimple w:instr=" PAGE "><w:r><w:t>1</w:t></w:r></w:fldSimple></w:p></w:ftr>'
        out = doc_pages.Marker(xml.encode(), pages=True).result().decode()
        self.assertLess(out.index("QZPQ"), out.index("<w:fldSimple"))
        self.assertGreater(out.index("QZEQ"), out.index("</w:fldSimple>"))

    def test_not_a_docx(self):
        self.path.write_bytes(b"nope")
        for name, want in (("doc_pages.py", 1), ("text_count.py", 1), ("docx_leftovers.py", 3)):
            self.assertEqual(self.tool(name)[0], want)

    def test_count(self):
        c = text_count.count("孔雀，不是 a feather-1.\u3000好")
        self.assertEqual((c["total"], c["cjk_characters"], c["cjk_punctuation"], c["other_words"]), (8, 5, 1, 2))

    def test_deleted_text_is_not_counted(self):
        self.path.write_bytes(docx(para("孔雀") + '<w:p><w:del w:id="1" w:author="a"><w:r><w:delText>羽毛</w:delText>'
                                   "</w:r></w:del></w:p>"))
        self.assertEqual(self.tool("text_count.py")[1]["body"]["total"], 2)

    def test_leftovers(self):
        self.path.write_bytes(docx(para("fine")))
        self.assertEqual(self.tool("docx_leftovers.py")[0], 0)
        self.path.write_bytes(docx(
            '<w:p><w:ins w:id="1" w:author="a"><w:r><w:t>new</w:t></w:r></w:ins>'
            '<w:r><w:rPr><w:vanish/></w:rPr><w:t>secret</w:t></w:r></w:p>'
            + para("TODO 待補資料") + para("Error! Reference source not found.")))
        code, r = self.tool("docx_leftovers.py")
        self.assertEqual((code, r["insertions"], r["hidden_text"]), (1, ["new"], ["secret"]))
        self.assertEqual((len(r["placeholders"]), len(r["broken_references"])), (2, 1))


if __name__ == "__main__":
    unittest.main()
