#!/usr/bin/env python3
"""List what is still inside a DOCX that looks finished: revisions, comments, hidden text,
broken references and placeholders. Findings are candidates; a person decides.

Exit codes: 0 nothing found, 1 something found, 3 could not measure.
"""
import argparse
import json
import re
import sys

import doc_lib as d

PLACEHOLDER = re.compile(r"TODO|TBD|FIXME|lorem ipsum|X{3,}|[○〇]{2,}|待補|待確認|待填|此處插入|請輸入|按一下或點選這裡|"
                         r"Click or tap here", re.I)
BROKEN = re.compile(r"Error! (?:Reference|Bookmark)[^.。]*|錯誤[!！][^。]*?(?:參照來源|書籤)[^。]*")


def clip(text):
    return text.strip()[:60]


def scan(path):
    out = {"insertions": [], "deletions": [], "moves": 0, "comments": [], "hidden_text": [],
           "broken_references": [], "placeholders": []}
    with d.open_docx(path) as z:
        for name in d.parts(z, r"word/(document|footnotes|endnotes|header\d*|footer\d*)\.xml"):
            for node in d.walk(d.tree(z, name)):
                if node.tag in (d.W + "ins", d.W + "del"):
                    kind, tag = ("insertions", "t") if node.tag == d.W + "ins" else ("deletions", "delText")
                    out[kind].append(clip("".join(t.text or "" for t in node.iter(d.W + tag))))
                elif node.tag == d.W + "moveFrom":
                    out["moves"] += 1
                elif node.tag == d.W + "r":
                    off = node.find(f"{d.W}rPr/{d.W}vanish")
                    text = "".join(t.text or "" for t in node.findall(d.W + "t"))
                    if off is not None and off.get(d.W + "val") not in ("0", "false") and text.strip():
                        out["hidden_text"].append(clip(text))
                elif node.tag == d.W + "p":
                    text = "".join(t.text or "" for t in node.iter(d.W + "t"))
                    out["placeholders"] += [f"{m.group()}: {clip(text[max(0, m.start() - 15):])}"
                                            for m in PLACEHOLDER.finditer(text)]
                    out["broken_references"] += [clip(m.group()) for m in BROKEN.finditer(text)]
        if "word/comments.xml" in z.namelist():
            out["comments"] = [clip("".join(t.text or "" for t in c.iter(d.W + "t")))
                               for c in d.tree(z, "word/comments.xml").iter(d.W + "comment")]
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("file")
    a = p.parse_args()
    try:
        found = scan(a.file)
    except (d.ToolError, d.ET.ParseError, OSError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        return 3
    print(json.dumps({"file": a.file, "clean": not any(found.values()), **found}, ensure_ascii=False, indent=2))
    return 1 if any(found.values()) else 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    sys.exit(main())
