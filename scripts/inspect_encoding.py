#!/usr/bin/env python3
"""Inspect candidate encodings locally; never execute decoded bytes."""
import argparse
import base64
import binascii
import json
import re
import sys

def inspect(s):
    if len(s) > 65536:
        raise ValueError("input exceeds 65536 characters")
    out = []
    def add(kind, raw):
        try:
            raw.decode("utf-8")
            utf8 = True
        except UnicodeDecodeError:
            utf8 = False
        out.append({"candidate": kind, "bytes": len(raw), "valid_utf8": utf8})
    if s and len(s) % 2 == 0 and re.fullmatch(r"[0-9a-fA-F]+", s):
        add("hex", bytes.fromhex(s))
    for kind, alphabet, alt in [
        ("base64", r"[A-Za-z0-9+/]+={0,2}", None),
        ("base64url", r"[A-Za-z0-9_-]+={0,2}", b"-_")]:
        if not re.fullmatch(alphabet, s):
            continue
        padded = s + "=" * (-len(s) % 4)
        try:
            raw = base64.b64decode(padded, altchars=alt, validate=True)
            canonical = base64.b64encode(raw, altchars=alt).decode("ascii")
            if s in (canonical, canonical.rstrip("=")):
                add(kind, raw)
        except (ValueError, binascii.Error):
            pass
    return {"candidates": out, "digest_algorithm": None,
            "note": "Syntax candidates only; context determines intended format. No decoded content printed."}

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.parse_args()
    try:
        print(json.dumps(inspect(sys.stdin.read(65537).rstrip("\r\n")), indent=2))
    except ValueError as e:
        p.error(str(e))
