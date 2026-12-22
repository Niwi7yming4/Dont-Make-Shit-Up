#!/usr/bin/env python3
"""Report fontconfig availability and matching; not actual rendering."""
import argparse
import json
import shutil
import subprocess

def run(*args):
    return subprocess.run(args, check=True, capture_output=True, text=True, timeout=20).stdout

def probe(names):
    if not all(shutil.which(x) for x in ("fc-list", "fc-match")):
        return {"status": "fontconfig unavailable", "fonts": []}
    families = {f.strip().casefold() for line in run("fc-list", "-f", "%{family}\\n").splitlines() for f in line.split(",")}
    result = []
    for name in names:
        match = run("fc-match", "-f", "%{family}\\n%{file}\\n", "--", name).splitlines()
        result.append({"requested": name, "listed_exact_family": name.casefold() in families,
                       "matched_family": match[0] if match else None,
                       "matched_file": match[1] if len(match) > 1 else None})
    return {"status": "fontconfig inventory only; rendering not checked", "fonts": result}

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fonts", nargs="*", default=["Times New Roman", "DFKai-SB"])
    args = parser.parse_args()
    try:
        print(json.dumps(probe(args.fonts), ensure_ascii=False, indent=2))
    except (OSError, subprocess.SubprocessError) as exc:
        print(json.dumps({"status": "probe failed", "error": str(exc)}, ensure_ascii=False))
        raise SystemExit(1)
