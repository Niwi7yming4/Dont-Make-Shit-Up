#!/usr/bin/env python3
"""Find the real pages of a DOCX or PDF.

A DOCX stores no page numbers, only a cached count from its last save. This lays the
document out and reports, for each physical page, the number actually printed on it.

  doc_pages.py report.docx                     count, printed numbers, table of contents
  doc_pages.py report.docx --find "第三章"      which page the text is on
  doc_pages.py report.pdf                      best for a file exported from Word

Exit codes: 0 done, 1 could not measure, 2 usage.
"""
import argparse
import json
import re
import sys
import tempfile
import zipfile
from pathlib import Path
from xml.parsers import expat

import doc_lib as d

NUMBER = r"(?:\d{1,4}|[ivxlcdm]{1,8}|[IVXLCDM]{1,8})"
TINY = '<w:r><w:rPr><w:sz w:val="2"/><w:szCs w:val="2"/></w:rPr><w:t>%s</w:t></w:r>'


def squash(text):
    return re.sub(r"\s+", "", text)


class Marker:
    """Insert tiny markers around PAGE fields, or after the first text following a bookmark.

    Uses byte offsets, so everything else stays exactly as Word wrote it.
    """

    def __init__(self, xml, pages=False, bookmarks=()):
        self.xml, self.pages, self.bookmarks = xml, pages, list(bookmarks)
        self.inserts, self.runs, self.fields, self.simple = [], [], [], []
        self.waiting, self.in_instr, self.in_text, self.nested = [], False, False, 0
        p = self.p = expat.ParserCreate()
        p.StartElementHandler, p.EndElementHandler, p.CharacterDataHandler = self.start, self.end, self.chars
        p.Parse(xml, True)

    def add(self, at, text):
        self.inserts.append((at, (TINY % text).encode()))

    def after_tag(self):
        return self.xml.index(b">", self.p.CurrentByteIndex) + 1

    def start(self, tag, attrs):
        at = self.p.CurrentByteIndex
        if tag == "w:r":
            self.runs.append({"at": at, "close": 0, "text": False})
        elif tag == "w:fldChar" and self.runs:
            kind = attrs.get("w:fldCharType")
            if kind == "begin":
                self.fields.append({"at": self.runs[-1]["at"], "instr": ""})
            elif kind == "end" and self.fields:
                field = self.fields.pop()
                if self.is_page(field["instr"]):
                    if self.fields or self.simple:
                        self.nested += 1
                    elif self.pages:
                        self.add(field["at"], "QZPQ")
                        self.runs[-1]["close"] += 1
        elif tag == "w:fldSimple":
            self.simple.append(self.is_page(attrs.get("w:instr", "")))
            if self.simple[-1] and self.pages:
                self.add(at, "QZPQ")
        elif tag == "w:bookmarkStart" and attrs.get("w:name") in self.bookmarks:
            self.waiting.append(self.bookmarks.index(attrs["w:name"]))
        self.in_instr, self.in_text = tag == "w:instrText", tag == "w:t"

    def end(self, tag):
        if tag == "w:r":
            run = self.runs.pop()
            for _ in range(run["close"]):
                self.add(self.after_tag(), "QZEQ")
            if run["text"] and self.waiting and not self.fields and not self.runs:
                for n in self.waiting:
                    self.add(self.after_tag(), f"QZB{n}Q")
                self.waiting = []
        elif tag == "w:fldSimple" and self.simple.pop() and self.pages:
            self.add(self.after_tag(), "QZEQ")
        self.in_instr = self.in_text = False

    def chars(self, data):
        if self.in_instr and self.fields:
            self.fields[-1]["instr"] += data
        if self.in_text and self.runs and data.strip():
            self.runs[-1]["text"] = True

    @staticmethod
    def is_page(instr):
        return instr.split()[:1] and instr.split()[0].upper() == "PAGE"

    def result(self):
        out, last = [], 0
        for at, text in sorted(self.inserts, key=lambda x: x[0]):
            out += [self.xml[last:at], text]
            last = at
        return b"".join(out + [self.xml[last:]])


def page_references(root):
    """Every PAGEREF (table of contents, cross-reference) with the number cached in the file."""
    found = []
    for para in root.iter(d.W + "p"):
        stack, whole, here = [], "", []
        for node in d.walk(para):
            if node.tag == d.W + "fldChar":
                kind = node.get(d.W + "fldCharType")
                if kind == "begin":
                    stack.append({"instr": "", "shown": "", "result": False})
                elif kind == "separate" and stack:
                    stack[-1]["result"] = True
                elif kind == "end" and stack:
                    field = stack.pop()
                    words = field["instr"].split()
                    if len(words) > 1 and words[0].upper() == "PAGEREF":
                        here.append((words[1], field["shown"].strip()))
            elif node.tag == d.W + "instrText" and stack:
                stack[-1]["instr"] += node.text or ""
            elif node.tag == d.W + "t":
                pageref = stack and stack[-1]["result"] and "PAGEREF" in stack[-1]["instr"].upper()
                if pageref:
                    stack[-1]["shown"] += node.text or ""
                else:
                    whole += node.text or ""
        found += [{"text": whole.strip()[:80], "bookmark": b, "number_in_file": n} for b, n in here]
    return found


def measure_docx(path, engine):
    with d.open_docx(path) as z, tempfile.TemporaryDirectory() as tmp:
        names = z.namelist()
        report = {"saved_in_file": d.saved_metadata(z)}
        refs = page_references(d.tree(z, "word/document.xml"))
        marks = list(dict.fromkeys(r["bookmark"] for r in refs))
        plain, marked = Path(tmp) / "plain.pdf", Path(tmp) / "marked.pdf"
        used = d.to_pdf(path, plain, engine)
        pages = d.pdf_pages(plain)

        # Second layout of a private copy with markers. Trusted only if nothing moved.
        copy, nested, fields, trouble = Path(tmp) / "copy.docx", 0, 0, None
        try:
            with zipfile.ZipFile(copy, "w", zipfile.ZIP_DEFLATED) as out:
                for name in names:
                    data = z.read(name)
                    if re.fullmatch(r"word/(header|footer)\d*\.xml", name):
                        m = Marker(d.part(z, name), pages=True)
                        data, nested, fields = m.result(), nested + m.nested, fields + len(m.inserts)
                    elif name == "word/document.xml":
                        data = Marker(d.part(z, name), bookmarks=marks).result()
                    out.writestr(name, data)
            d.to_pdf(copy, marked, used)
            tagged = [squash(t) for t in d.pdf_pages(marked)]
            clean = [re.sub(r"QZ(?:P|E|B\d+)Q", "", t) for t in tagged]
            if [sorted(t) for t in clean] != [sorted(squash(t)) for t in pages]:
                trouble = "markers changed the layout, so printed numbers cannot be read reliably"
        except (d.ToolError, expat.ExpatError, ValueError) as exc:
            trouble = f"printed numbers could not be read: {exc}"

        report.update(engine=used, page_count=len(pages))
        printed, where = [None] * len(pages), {}
        if not trouble:
            for i, text in enumerate(tagged):
                shown = list(dict.fromkeys(re.findall(r"QZPQ(.*?)QZEQ", text)))
                printed[i] = " / ".join(shown) or None
                for n in re.findall(r"QZB(\d+)Q", text):
                    where.setdefault(marks[int(n)], i)
        report["printed_numbers"] = trouble or {str(i + 1): n for i, n in enumerate(printed)}
        notes = report["notes"] = []
        if nested:
            notes.append(f"{nested} PAGE field(s) sit inside a formula; their printed value is not reported")
        if not trouble and not fields:
            notes.append("headers and footers contain no plain PAGE field, so no automatic number is printed")
        missing = d.missing_fonts(z)
        if used == "word":
            report["certainty"] = "measured"
        else:
            report["certainty"] = "estimate"
            notes.append("LibreOffice breaks pages differently from Word; for Word's real pages, "
                         "export a PDF from Word and run this on the PDF")
            if missing:
                notes.append(f"fonts named in the file but not installed here (page breaks may shift): {missing}")
        saved = report["saved_in_file"].get("pages")
        if saved is not None and saved != len(pages):
            notes.append(f"the file says {saved} page(s) but layout gives {len(pages)}; the file's number is a cache")
        for r in refs:
            i = where.get(r["bookmark"])
            r["physical_page"] = None if i is None else i + 1
            r["printed_number"] = None if i is None else printed[i]
            r["matches"] = None if r["printed_number"] is None else r["printed_number"] == r["number_in_file"]
            del r["bookmark"]
        report["page_references"] = refs
        return report, pages, printed


def measure_pdf(path):
    """Page count is exact. A PDF does not say which text is the page number, so that part is a guess."""
    pages, printed = d.pdf_pages(path), []
    pattern = re.compile(rf"[-–—\s第]*({NUMBER})\s*(?:頁|/\s*\d+|of\s+\d+)?[-–—\s]*")
    for text in pages:
        lines = [x.strip() for x in text.splitlines() if x.strip()]
        hits = [m.group(1) for m in map(pattern.fullmatch, lines[-1:] + lines[:1]) if m]
        printed.append(hits[0] if hits else None)
    notes = ["page_count is exact for this PDF; printed_numbers_guess reads the first or last line of each page"]
    producer = d.pdf_producer(path)
    if "libreoffice" in (producer or "").lower():
        notes.append("this PDF was made by LibreOffice; Word may paginate the same DOCX differently")
    return {"engine": "pdf", "producer": producer, "page_count": len(pages), "certainty": "measured",
            "printed_numbers_guess": {str(i + 1): n for i, n in enumerate(printed)}, "notes": notes}, pages, printed


def measure(path, engine="auto"):
    path = Path(path)
    if not path.is_file():
        raise d.ToolError(f"file does not exist: {path}")
    kind = path.suffix.lower()
    if kind == ".pdf":
        return measure_pdf(path)
    if kind in (".docx", ".docm"):
        return measure_docx(path, engine)
    raise d.ToolError("expected a .docx or .pdf file")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("file")
    p.add_argument("--find", action="append", default=[], metavar="TEXT", help="report the pages containing TEXT")
    p.add_argument("--engine", choices=["auto", "word", "libreoffice"], default="auto")
    a = p.parse_args()
    if any(not squash(q) for q in a.find):
        p.error("--find needs some text")
    try:
        report, pages, printed = measure(a.file, a.engine)
    except (d.ToolError, d.ET.ParseError, OSError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        return 1
    if a.find:
        flat = [squash(t) for t in pages]
        report["find"] = {q: [{"physical_page": i + 1, "printed_number": printed[i]}
                              for i, t in enumerate(flat) if squash(q) in t] for q in a.find}
    print(json.dumps({"file": a.file, **report}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    sys.exit(main())
