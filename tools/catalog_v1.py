"""Rebuild the single-file catalogue (format version 1) from the split files, and prove the split lost nothing.

    python3 tools/catalog_v1.py --against 54a04a9      # compare with catalog.json as it stood at that commit
    python3 tools/catalog_v1.py --write /tmp/v1.json   # write the rebuilt single file

The rebuild reads catalog.json and the division files on its own, with no help from common.load_catalog():
the rigs table and every division's "files" record are taken out, each render's rig id is replaced by the
rig it names, the symbols of all division files go back under "symbols", and formatVersion goes back to 1.
--against compares the result with the old file twice: as parsed JSON (every key and value equal) and as
bytes, written the way the version 1 saver wrote it. Exit 1 when either differs.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def rebuild():
    index = json.loads((ROOT / "catalog.json").read_text(encoding="utf-8"))
    rigs = index.pop("rigs")
    out, symbols = {}, {}
    for k, v in index.items():
        if k == "formatVersion":
            v = 1
        if k == "divisions":
            divs = {}
            for div, d in v.items():
                d = dict(d)
                for f in d.pop("files"):
                    part = json.loads((ROOT / f["path"]).read_text(encoding="utf-8"))
                    if part.get("division") != div:
                        sys.exit("%s holds division %r, not %s" % (f["path"], part.get("division"), div))
                    for key, sym in part["symbols"].items():
                        if key in symbols:
                            sys.exit("%s is in two division files" % key)
                        r = sym.get("render")
                        if r and isinstance(r.get("rig"), str):
                            r["rig"] = rigs[r["rig"]]
                        symbols[key] = sym
                divs[div] = d
            v = divs
        out[k] = v
        if k == "divisions":
            out["symbols"] = symbols
    return out


def v1_text(cat):
    """The bytes the version 1 saver (tools/common.py before the split) wrote for this dict."""
    lines = ["{"]
    keys = list(cat)
    for i, k in enumerate(keys):
        end = "," if i < len(keys) - 1 else ""
        if k == "symbols":
            lines.append(' "symbols": {')
            sk = sorted(cat[k])
            for j, s in enumerate(sk):
                lines.append("  %s: %s%s" % (json.dumps(s), json.dumps(cat[k][s], ensure_ascii=False, separators=(",", ":")),
                                               "," if j < len(sk) - 1 else ""))
            lines.append(" }" + end)
        else:
            body = json.dumps(cat[k], indent=1, ensure_ascii=False).replace("\n", "\n ")
            lines.append(" %s: %s%s" % (json.dumps(k), body, end))
    lines.append("}")
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--against", help="a git revision whose catalog.json is the single file to compare with")
    ap.add_argument("--write", help="write the rebuilt single file here")
    a = ap.parse_args()
    cat = rebuild()
    text = v1_text(cat)
    if a.write:
        Path(a.write).write_text(text, encoding="utf-8")
        print("wrote %s, %d bytes, %d symbols" % (a.write, len(text.encode("utf-8")), len(cat["symbols"])))
    if a.against:
        old_text = subprocess.run(["git", "-C", str(ROOT), "show", a.against + ":catalog.json"],
                                  capture_output=True, text=True, check=True).stdout
        old = json.loads(old_text)
        same_json = old == cat
        same_bytes = old_text == text
        renders = sum(1 for s in cat["symbols"].values() if s.get("render"))
        print("against %s: %d symbols, %d renders; parsed JSON %s; bytes %s (%d)"
              % (a.against, len(cat["symbols"]), renders, "equal" if same_json else "DIFFER",
                 "equal" if same_bytes else "DIFFER", len(old_text.encode("utf-8"))))
        sys.exit(0 if same_json and same_bytes else 1)


if __name__ == "__main__":
    main()
