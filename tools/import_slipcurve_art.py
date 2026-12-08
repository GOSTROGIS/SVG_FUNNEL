"""Import the SVG artwork of every symbol from a SlipCurve checkout, byte for byte.

    python3 tools/import_slipcurve_art.py /path/to/slipcurve

What it does:
  * runs tools/extract_packs.mjs (Node) on engine/symbols/div*.js, which hands back each pack exactly as
    SlipCurve's MCSYM.register() receives it;
  * writes svg/<div>/<key>-<style>.svg for every style of every symbol. A file is the catalogue's
    svgWrap prefix, then the artwork string unchanged, then the suffix. The sha256 of the artwork string
    is recorded as importedSha256, so the check can prove the middle of the file is the pack's string;
  * writes the symbol records into the catalogue (catalog.json and svg/<div>/symbols.json, through
    common.save_catalog) and keeps any render record already there.

It keeps any SVG that was redrawn in this repository (the artwork in the file no longer matches
importedSha256) unless --force is given, so a redrawing is never lost to a re-import.
"""
import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from common import ROOT, STYLES, KEY_RE, CATALOG, FORMAT, FORMAT_VERSION, sha256, load_catalog, save_catalog, inner_art

PREFIX = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 54 48">'
SUFFIX = "</svg>\n"


def git(root, *args):
    try:
        return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def redrawn_here(rec):
    """True when the SVG in this repository no longer holds the artwork that was imported."""
    try:
        inner = inner_art((ROOT / rec["path"]).read_bytes(), PREFIX, SUFFIX)
    except (OSError, ValueError):
        return False
    return sha256(inner) != rec.get("importedSha256")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("slipcurve", help="path of a SlipCurve checkout")
    ap.add_argument("--force", action="store_true", help="overwrite SVGs that were redrawn in this repository")
    a = ap.parse_args()
    sc = Path(a.slipcurve).resolve()
    out = subprocess.run(["node", str(ROOT / "tools" / "extract_packs.mjs"), str(sc)], capture_output=True, text=True)
    if out.returncode:
        sys.exit("extract_packs.mjs failed: " + out.stderr)
    packs = json.loads(out.stdout)

    cat = load_catalog() if CATALOG.exists() else {}
    old = cat.get("symbols", {})
    symbols, divisions, kept, written = {}, {}, [], 0
    for pack in sorted(packs, key=lambda p: p["division"]):
        div = pack["division"]
        divisions[div] = {"title": pack.get("title"), "folder": "svg/" + div, "count": len(pack["order"]),
                          "pack": pack["file"], "packSource": pack.get("source")}
        for key in pack["order"]:
            if not KEY_RE.match(key):
                sys.exit("key %r does not match %s" % (key, KEY_RE.pattern))
            meta = pack["meta"][key]
            art = {}
            for style in STYLES:
                inner = (pack["art"].get(key) or {}).get(style)
                if style not in (meta.get("styles") or []) or not isinstance(inner, str):
                    continue
                path = "svg/%s/%s-%s.svg" % (div, key, style)
                prev = (old.get(key) or {}).get("art", {}).get(style)
                redrawn = prev and redrawn_here(prev)
                if redrawn and not a.force:
                    art[style] = dict(prev, redrawn=True)
                    kept.append(path)
                    continue
                data = (PREFIX + inner + SUFFIX).encode("utf-8")
                target = ROOT / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
                written += 1
                art[style] = {"path": path, "bytes": len(data), "sha256": sha256(data),
                              "importedSha256": sha256(inner.encode("utf-8"))}
            symbols[key] = {"div": div, "name": meta.get("name"), "artSrc": meta.get("artSrc"), "art": art,
                            "render": (old.get(key) or {}).get("render")}

    head = git(sc, "rev-parse", "HEAD")
    packs_commit = git(sc, "log", "-1", "--format=%H", "--", "engine/symbols")
    cat_out = {
        "format": FORMAT,
        "formatVersion": FORMAT_VERSION,
        "repository": "GOSTROGIS/SVG_FUNNEL",
        "site": "https://gostrogis.github.io/SVG_FUNNEL/",
        "raw": "https://raw.githubusercontent.com/GOSTROGIS/SVG_FUNNEL/main/",
        "styles": list(STYLES),
        "svgWrap": {"prefix": PREFIX, "suffix": SUFFIX,
                    "note": "A symbol SVG is prefix + artwork + suffix. The artwork is the string SlipCurve registers. "
                            "viewBox 0 0 54 48 is the frame MCSYM.svg() gives every style."},
        "importedFrom": {"repository": "GOSTROGIS/SLIPCURVE", "commit": head, "packsCommit": packs_commit,
                         "packs": "engine/symbols/div*.js", "generator": "tools/symbolgen.mjs",
                         "importedAt": datetime.now(timezone.utc).replace(microsecond=0).isoformat()},
        "licence": cat.get("licence") or {
            "art": "No licence note came with the SVG artwork. The packs name their source as the owner's kit "
                   "(tools/symbolkit, 2026-09-07), and each symbol keeps its artSrc record from the pack.",
            "renders": "No licence note came with the renders. Each render record names the products it depicts and "
                       "the public documents its dimensions were read from."},
        "divisions": divisions,
        "symbols": symbols,
    }
    for k, v in cat.items():
        if k not in cat_out:
            cat_out[k] = v
    save_catalog(cat_out)
    print("symbols %d, SVG files written %d, redrawn files kept %d" % (len(symbols), written, len(kept)))


if __name__ == "__main__":
    main()
