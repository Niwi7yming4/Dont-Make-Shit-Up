"""Shared DOCX/PDF reading. Stdlib only; uses Word, LibreOffice, poppler or pypdf when present."""
import os
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"
MAX_PART = 200 * 1024 * 1024


class ToolError(Exception):
    pass


def open_docx(path):
    try:
        z = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as exc:
        raise ToolError(f"not a readable DOCX: {exc}")
    if "word/document.xml" not in z.namelist():
        z.close()
        raise ToolError("not a DOCX: word/document.xml is missing")
    return z


def part(z, name):
    if z.getinfo(name).file_size > MAX_PART:
        raise ToolError(f"{name} is too large")
    data = z.read(name)
    if b"<!DOCTYPE" in data[:4096]:
        raise ToolError(f"{name} contains a DOCTYPE; refused")
    return data


def tree(z, name):
    return ET.fromstring(part(z, name))


def parts(z, pattern):
    return sorted(n for n in z.namelist() if re.fullmatch(pattern, n))


def walk(node):
    """Document order, without the duplicate copy Word keeps for old readers."""
    if node.tag == FALLBACK:
        return
    yield node
    for child in node:
        yield from walk(child)


def saved_metadata(z):
    """What the last program wrote into the file. A cache, not a measurement."""
    out = {}
    if "docProps/app.xml" in z.namelist():
        for node in tree(z, "docProps/app.xml"):
            key = node.tag.rsplit("}", 1)[-1]
            if key in ("Pages", "Words", "Characters", "Application"):
                out[key.lower()] = int(node.text) if (node.text or "").isdigit() else node.text
    return out


# ---- layout engines ----
WORD = """$ErrorActionPreference='Stop'
$w=New-Object -ComObject Word.Application
try { $w.Visible=$false; $w.DisplayAlerts=0; $w.AutomationSecurity=3
$d=$w.Documents.Open($env:DMSU_IN,$false,$true)
$d.ExportAsFixedFormat($env:DMSU_OUT,17); $d.Close(0) } finally { $w.Quit() }"""


def to_pdf(docx, out, engine="auto"):
    """Lay out docx into the PDF file out. Returns the engine used."""
    docx, out, problems = Path(docx).resolve(), Path(out).resolve(), []
    if engine in ("auto", "word"):
        shell = shutil.which("powershell") if os.name == "nt" else None
        if shell:
            try:
                subprocess.run([shell, "-NoProfile", "-NonInteractive", "-Command", WORD], check=True,
                               capture_output=True, timeout=300,
                               env={**os.environ, "DMSU_IN": str(docx), "DMSU_OUT": str(out)})
                if out.is_file():
                    return "word"
            except subprocess.SubprocessError as exc:
                problems.append(f"Word: {type(exc).__name__}")
        else:
            problems.append("Word: only available on Windows")
    if engine in ("auto", "libreoffice"):
        office = shutil.which("soffice") or shutil.which("libreoffice")
        for guess in (r"C:\Program Files\LibreOffice\program\soffice.exe",
                      "/Applications/LibreOffice.app/Contents/MacOS/soffice"):
            office = office or (guess if os.path.isfile(guess) else None)
        if office:
            with tempfile.TemporaryDirectory() as tmp:
                try:
                    subprocess.run([office, f"-env:UserInstallation={(Path(tmp) / 'profile').as_uri()}",
                                    "--headless", "--convert-to", "pdf", "--outdir", tmp, str(docx)],
                                   check=True, capture_output=True, timeout=300)
                except (OSError, subprocess.SubprocessError) as exc:
                    problems.append(f"LibreOffice: {type(exc).__name__}")
                made = Path(tmp) / (docx.stem + ".pdf")
                if made.is_file():
                    shutil.copyfile(made, out)
                    return "libreoffice"
            problems.append("LibreOffice: produced no PDF")
        else:
            problems.append("LibreOffice: not installed")
    raise ToolError("cannot lay out the document (" + "; ".join(problems) + ")")


def pdf_pages(path):
    """Text of every physical page; the list length is the page count."""
    if shutil.which("pdftotext") and shutil.which("pdfinfo"):
        try:
            opts = dict(capture_output=True, check=True, timeout=300)
            info = subprocess.run(["pdfinfo", str(path)], **opts).stdout.decode("utf-8", "replace")
            text = subprocess.run(["pdftotext", "-raw", "-enc", "UTF-8", str(path), "-"], **opts).stdout
        except subprocess.SubprocessError as exc:
            raise ToolError(f"cannot read PDF: {type(exc).__name__}")
        count = int(re.search(r"^Pages:\s+(\d+)", info, re.M).group(1))
        pages = text.decode("utf-8", "replace").split("\f")
        return (pages + [""] * count)[:count]
    try:
        import pypdf
    except ImportError:
        raise ToolError("reading a PDF needs poppler (pdftotext, pdfinfo) or the pypdf package")
    try:
        return [p.extract_text() or "" for p in pypdf.PdfReader(str(path)).pages]
    except Exception as exc:  # pypdf raises many types on damaged files
        raise ToolError(f"cannot read PDF: {type(exc).__name__}")


def pdf_producer(path):
    if not shutil.which("pdfinfo"):
        return None
    info = subprocess.run(["pdfinfo", str(path)], capture_output=True, timeout=60).stdout
    m = re.search(r"^Producer:\s+(.+)$", info.decode("utf-8", "replace"), re.M)
    return m.group(1).strip() if m else None


def missing_fonts(z):
    """Fonts named in the DOCX that this machine lacks; None if that cannot be checked."""
    if not shutil.which("fc-list"):
        return None
    named, themes = set(), set()
    for name in parts(z, r"word/(document|styles|header\d*|footer\d*)\.xml"):
        for node in tree(z, name).iter(W + "rFonts"):
            named |= {node.get(W + a) for a in ("ascii", "hAnsi", "eastAsia")} - {None, ""}
            themes |= {node.get(W + a) for a in ("asciiTheme", "hAnsiTheme")} - {None}
    # Word usually names body fonts indirectly, through the theme.
    for name in parts(z, r"word/theme/theme\d*\.xml") if themes else []:
        for node in tree(z, name).iter():
            size = node.tag.rsplit("}", 1)[-1]
            if size in ("majorFont", "minorFont") and any(t.startswith(size[:5]) for t in themes):
                named |= {f.get("typeface") for f in node if f.tag.endswith("}latin")} - {None, ""}
    listing = subprocess.run(["fc-list", ":", "family"], capture_output=True, timeout=60).stdout
    have = {f.strip().replace("\\", "").casefold()
            for line in listing.decode("utf-8", "replace").splitlines() for f in line.split(",")}
    return sorted(f for f in named if f.casefold() not in have)
