#!/usr/bin/env python3
"""Count the text that is really in a DOCX, PDF, TXT or MD file.

total = each Chinese/Japanese character or full-width mark counts 1, each other run of
non-space characters counts 1. This is close to Word's word count, not identical.
Korean is counted by space-separated words. Exit codes: 0 done, 1 could not measure.
"""
import argparse
import json
import re
import sys
from pathlib import Path

import doc_lib as d

CJK = r"\u2e80-\u9fff\uf900-\ufaff\uff00-\uffef\U00020000-\U0003ffff"
MARK = r"\u3000-\u303f\uff00-\uff0f\uff1a-\uff20\uff3b-\uff40\uff5b-\uff65"


def count(text):
    wide = re.findall(f"[{CJK}]", text.replace("\u3000", " "))
    other = re.findall(rf"[^\s{CJK}]+", text)
    marks = sum(bool(re.match(f"[{MARK}]", c)) for c in wide)
    return {"total": len(wide) + len(other), "cjk_characters": len(wide) - marks, "cjk_punctuation": marks,
            "other_words": len(other), "characters_without_spaces": len(re.sub(r"\s", "", text))}


def docx_text(z, name):
    out = []
    for node in d.walk(d.tree(z, name)):
        if node.tag == d.W + "p":
            out.append("\n")
        elif node.tag in (d.W + "tab", d.W + "br", d.W + "cr"):
            out.append(" ")
        elif node.tag == d.W + "t":  # deleted text is w:delText, so it is left out
            out.append(node.text or "")
    return "".join(out)


def measure(path):
    path = Path(path)
    if not path.is_file():
        raise d.ToolError(f"file does not exist: {path}")
    kind = path.suffix.lower()
    if kind in (".docx", ".docm"):
        with d.open_docx(path) as z:
            out = {"body": count(docx_text(z, "word/document.xml"))}
            for key in ("footnotes", "endnotes"):
                if f"word/{key}.xml" in z.namelist():
                    out[key] = count(docx_text(z, f"word/{key}.xml"))
            out["saved_in_file"] = d.saved_metadata(z)
            out["notes"] = ["body includes the table of contents, tables, captions and references; "
                            "headers, footers and deleted revisions are not counted"]
            return out
    if kind == ".pdf":
        return {"body": count("\n".join(d.pdf_pages(path))),
                "notes": ["includes headers, footers and page numbers; text inside images is not counted"]}
    if kind in (".txt", ".md"):
        return {"body": count(path.read_text(encoding="utf-8-sig")), "notes": []}
    raise d.ToolError("expected .docx, .pdf, .txt or .md")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("file")
    a = p.parse_args()
    try:
        print(json.dumps({"file": a.file, **measure(a.file)}, ensure_ascii=False, indent=2))
    except (d.ToolError, d.ET.ParseError, OSError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        return 1
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    sys.exit(main())
