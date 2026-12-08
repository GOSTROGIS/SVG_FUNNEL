"""Build and check the catalogue against the files. No GitHub Actions: run it before every push.

The catalogue is split (format version 2): catalog.json is a small index (the rigs table once, and per
division the path, bytes and sha256 of its symbols file), and svg/<div>/symbols.json holds that division's
symbol records, each render naming its rig by id. tools/common.py reads and writes the split; the tools
below work on the whole catalogue as one dict, as before.

    python3 tools/catalog.py check                       # exit 1 on any failure
    python3 tools/catalog.py check --slipcurve ../slipcurve   # also prove the art equals SlipCurve's packs
    python3 tools/catalog.py build                       # refresh bytes, sha256 and pixel sizes after an edit

check proves:
  * catalog.json is format version 2, every division's symbols file exists with the bytes and sha256 the index
    gives, names its own division, and no other symbols file lies in svg/;
  * every rig in the rigs table is named by its content (rig- and the first 12 hex of its sha256), every rig id
    a render names is in the table, and every rig in the table is used;
  * every symbol key is NN-token or an-token, sits in its division's folder, and each division's count holds;
  * every SVG exists, its bytes and sha256 match, and it is framed by svgWrap;
  * every render file (still, small, turntable, and the hero when there is one) exists, its bytes, sha256, pixel size and frame count match,
    and every render has a source record: at least one product with an https URL and its dimSources;
  * every file under svg/ is named by the catalogue, no PNG is in the repository, no file is over the size cap;
  * .nojekyll is present, so GitHub Pages serves the files as they are.
build marks an SVG redrawn when its artwork no longer equals importedSha256, so SlipCurve can list it.
build never changes importedSha256 and never touches a source record.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

from common import (ROOT, CATALOG, STYLES, KEY_RE, SAFE_PATH, FORMAT, FORMAT_VERSION, DIVISION_FORMAT, DIV_FILE_RE,
                    sha256, rig_id, load_catalog, save_catalog, webp_info, inner_art)

MAX_FILE = 1024 * 1024      # one file; the 1024 px PNG masters are what this keeps out
SKIP_DIRS = {".git"}
RENDER_PARTS = ("still", "small", "turn")
OPTIONAL_PARTS = ("hero",)   # opaque studio still, checked when present


def art_records(cat):
    for key, sym in cat["symbols"].items():
        for style, rec in (sym.get("art") or {}).items():
            yield key, style, rec


def render_records(cat):
    for key, sym in cat["symbols"].items():
        r = sym.get("render")
        if r:
            for part in RENDER_PARTS + OPTIONAL_PARTS:
                if part in r:
                    yield key, part, r[part]


def build(cat):
    changed = 0
    for _, _, rec in list(art_records(cat)) + list(render_records(cat)):
        path = ROOT / rec["path"]
        if not path.is_file():
            print("missing: " + rec["path"])
            continue
        data = path.read_bytes()
        new = {"bytes": len(data), "sha256": sha256(data)}
        info = webp_info(data) if rec["path"].endswith(".webp") else None
        if info:
            new["px"] = [info["width"], info["height"]]
            new["frames"] = info["frames"]
            if info["durations"]:
                new["frameMs"] = sorted(set(info["durations"]))
        if any(rec.get(k) != v for k, v in new.items()):
            rec.update(new)
            changed += 1
    for _, _, rec in art_records(cat):
        if is_redrawn(cat, rec):
            rec["redrawn"] = True
        else:
            rec.pop("redrawn", None)
    save_catalog(cat)
    redrawn = sum(1 for _, _, rec in art_records(cat) if is_redrawn(cat, rec))
    print("records refreshed: %d. SVGs redrawn here since import: %d" % (changed, redrawn))


def is_redrawn(cat, rec):
    try:
        inner = inner_art((ROOT / rec["path"]).read_bytes(), cat["svgWrap"]["prefix"], cat["svgWrap"]["suffix"])
    except (OSError, ValueError):
        return False
    return sha256(inner) != rec.get("importedSha256")


def check_layout():
    """The split files themselves, read raw. Returns (failures, division file paths named by the index)."""
    fails, named = [], set()
    try:
        index = json.loads(CATALOG.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return ["catalog.json cannot be read: %s" % e], named
    if index.get("format") != FORMAT or index.get("formatVersion") != FORMAT_VERSION:
        return ["catalog.json must be %s version %d" % (FORMAT, FORMAT_VERSION)], named
    if "symbols" in index:
        fails.append("catalog.json is the index and must not hold symbols")
    rigs = index.get("rigs")
    if not isinstance(rigs, dict):
        return fails + ["catalog.json has no rigs table"], named
    for rid, rig in rigs.items():
        if rid != rig_id(rig):
            fails.append("rig %s: the id is not made from its content (it would be %s)" % (rid, rig_id(rig)))
    used = set()
    for div, d in (index.get("divisions") or {}).items():
        files = d.get("files")
        if not isinstance(files, list) or not files:
            fails.append("division %s: no files record" % div)
            continue
        for f in files:
            path = f.get("path", "")
            m = DIV_FILE_RE.match(path)
            if not m or m.group(1) != div:
                fails.append("division %s: %r is not one of its symbols files" % (div, path))
                continue
            named.add(path)
            try:
                data = (ROOT / path).read_bytes()
            except OSError:
                fails.append("division %s: %s is missing" % (div, path))
                continue
            if len(data) != f.get("bytes") or sha256(data) != f.get("sha256"):
                fails.append("division %s: %s bytes or sha256 do not match the index (run tools/catalog.py build)" % (div, path))
            try:
                part = json.loads(data.decode("utf-8"))
            except ValueError:
                fails.append("%s is not JSON" % path)
                continue
            if part.get("format") != DIVISION_FORMAT or part.get("formatVersion") != FORMAT_VERSION or part.get("division") != div:
                fails.append("%s: must be %s version %d of division %s" % (path, DIVISION_FORMAT, FORMAT_VERSION, div))
            for key, sym in (part.get("symbols") or {}).items():
                r = (sym or {}).get("render") or {}
                if isinstance(r.get("rig"), dict):
                    fails.append("%s: the rig is written out, not named by id" % key)
                elif isinstance(r.get("rig"), str):
                    used.add(r["rig"])
                    if r["rig"] not in rigs:
                        fails.append("%s: rig %s is not in the rigs table" % (key, r["rig"]))
    for rid in sorted(set(rigs) - used):
        fails.append("rig %s: in the rigs table, named by no render" % rid)
    for f in (ROOT / "svg").glob("*/symbols*.json"):
        rel = f.relative_to(ROOT).as_posix()
        if rel not in named:
            fails.append("%s: a symbols file the index does not name" % rel)
    return fails, named


def check(cat, slipcurve=None, layout=None):
    fails, notes = [], []

    def fail(msg):
        fails.append(msg)

    layout_fails, div_files = layout if layout else ([], set())
    fails.extend(layout_fails)
    for field in ("format", "formatVersion", "styles", "svgWrap", "divisions", "symbols", "site", "raw"):
        if field not in cat:
            fail("catalog.json has no %r" % field)
    if cat.get("format") != FORMAT or cat.get("formatVersion") != FORMAT_VERSION:
        fail("format must be %s version %d" % (FORMAT, FORMAT_VERSION))
    if fails:
        return fails, notes
    prefix, suffix = cat["svgWrap"]["prefix"], cat["svgWrap"]["suffix"]
    named = set(div_files)
    per_div = {}

    for key, sym in cat["symbols"].items():
        div = sym.get("div")
        if not KEY_RE.match(key) or key.split("-")[0] != div:
            fail("%s: key and division %r disagree" % (key, div))
        if div not in cat["divisions"]:
            fail("%s: division %r is not listed" % (key, div))
        per_div[div] = per_div.get(div, 0) + 1
        if not sym.get("art"):
            fail("%s: no SVG artwork" % key)
        for style in sym.get("art") or {}:
            if style not in STYLES:
                fail("%s: unknown style %r" % (key, style))

    for div, d in cat["divisions"].items():
        if per_div.get(div, 0) != d.get("count"):
            fail("division %s declares %s symbols and lists %d" % (div, d.get("count"), per_div.get(div, 0)))

    def check_file(key, what, rec, folder):
        path = rec.get("path", "")
        if not SAFE_PATH.match(path) or ".." in path or not path.startswith(folder + "/"):
            fail("%s %s: path %r is not inside %s" % (key, what, path, folder))
            return None
        f = ROOT / path
        if not f.is_file():
            fail("%s %s: %s is missing" % (key, what, path))
            return None
        data = f.read_bytes()
        named.add(path)
        if len(data) != rec.get("bytes") or sha256(data) != rec.get("sha256"):
            fail("%s %s: %s bytes or sha256 do not match (run tools/catalog.py build after an edit)" % (key, what, path))
        return data

    redrawn = 0
    for key, style, rec in art_records(cat):
        data = check_file(key, style, rec, "svg/" + cat["symbols"][key]["div"])
        if data is None:
            continue
        if not rec["path"].endswith("-%s.svg" % style):
            fail("%s %s: file name does not name its style" % (key, style))
        try:
            inner = inner_art(data, prefix, suffix)
        except ValueError:
            fail("%s %s: SVG is not framed by svgWrap" % (key, style))
            continue
        if not inner.strip():
            fail("%s %s: empty artwork" % (key, style))
        if sha256(inner) != rec.get("importedSha256"):
            redrawn += 1
            if rec.get("redrawn") is not True:
                fail("%s %s: redrawn here but not marked redrawn (run tools/catalog.py build)" % (key, style))
        elif "redrawn" in rec:
            fail("%s %s: marked redrawn but holds the imported artwork (run tools/catalog.py build)" % (key, style))

    renders = 0
    for key, sym in cat["symbols"].items():
        r = sym.get("render")
        if not r:
            continue
        renders += 1
        folder = "svg/%s/renders" % sym["div"]
        for style in r.get("styles") or []:
            if style not in ("trades", "layperson"):
                fail("%s render: a render may stand for trades or layperson, not %r" % (key, style))
        if not r.get("styles"):
            fail("%s render: names no style" % key)
        for part in RENDER_PARTS + OPTIONAL_PARTS:
            rec = r.get(part)
            if not rec:
                if part in RENDER_PARTS:
                    fail("%s render: no %s" % (key, part))
                continue
            data = check_file(key, part, rec, folder)
            if data is None:
                continue
            info = webp_info(data)
            if not info:
                fail("%s %s: not a WebP file" % (key, part))
                continue
            if rec.get("px") != [info["width"], info["height"]] or rec.get("frames") != info["frames"]:
                fail("%s %s: pixel size or frame count does not match the file" % (key, part))
        if r.get("turn") and (r["turn"].get("frames") or 0) < 2:
            fail("%s turn: a turntable needs more than one frame" % key)
        src = r.get("source") or {}
        products = src.get("products") or []
        if not any(isinstance(u, str) and u.startswith("https://") for p in products for u in (p.get("urls") or [])):
            fail("%s render: no product with an https URL in its source record" % key)
        for p in products:
            if not p.get("mfr") or not p.get("cat"):
                fail("%s render: a product without manufacturer or catalogue number" % key)
        if not src.get("dimSources") or not isinstance(src.get("values"), dict):
            fail("%s render: no dimSources, so nothing says which values were read, measured or not sourced" % key)

    for f in ROOT.rglob("*"):
        if any(part in SKIP_DIRS for part in f.relative_to(ROOT).parts) or not f.is_file():
            continue
        rel = f.relative_to(ROOT).as_posix()
        if rel.lower().endswith(".png"):
            fail("%s: PNG masters do not ship here; encode the still to WebP" % rel)
        if f.stat().st_size > MAX_FILE:
            fail("%s: %d bytes is over the %d byte cap" % (rel, f.stat().st_size, MAX_FILE))
        if rel.startswith("svg/") and rel not in named:
            fail("%s: not named by catalog.json" % rel)
    if not (ROOT / ".nojekyll").is_file():
        fail(".nojekyll is missing, so GitHub Pages would run Jekyll over the files")

    if slipcurve:
        out = subprocess.run(["node", str(ROOT / "tools" / "extract_packs.mjs"), str(slipcurve)], capture_output=True, text=True)
        if out.returncode:
            fail("extract_packs.mjs failed: " + out.stderr.strip())
        else:
            packs = json.loads(out.stdout)
            pack_keys, same, differ = set(), 0, 0
            for pack in packs:
                for key in pack["order"]:
                    pack_keys.add(key)
                    for style, inner in (pack["art"].get(key) or {}).items():
                        rec = (cat["symbols"].get(key) or {}).get("art", {}).get(style)
                        if not rec:
                            fail("%s %s: in SlipCurve's packs, not in this catalogue" % (key, style))
                            continue
                        if rec["importedSha256"] != sha256(inner.encode("utf-8")):
                            differ += 1
                        else:
                            same += 1
            missing = sorted(set(cat["symbols"]) - pack_keys)
            if missing:
                fail("in this catalogue, not in SlipCurve's packs: " + ", ".join(missing[:10]))
            notes.append("SlipCurve packs: %d artworks equal the import, %d changed in SlipCurve since" % (same, differ))

    notes.append("symbols %d, SVG files %d (redrawn here since import: %d), renders %d"
                 % (len(cat["symbols"]), sum(1 for _ in art_records(cat)), redrawn, renders))
    sizes = sorted(((ROOT / p).stat().st_size, p) for p in div_files if (ROOT / p).is_file())
    if sizes:
        notes.append("catalog.json %d bytes, %d symbols files, largest %s %d bytes (cap %d)"
                     % (CATALOG.stat().st_size, len(sizes), sizes[-1][1], sizes[-1][0], MAX_FILE))
    return fails, notes


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("check", "build"))
    ap.add_argument("--slipcurve", help="a SlipCurve checkout to compare the artwork with (needs Node)")
    a = ap.parse_args()
    try:
        cat = load_catalog()
    except (OSError, ValueError, KeyError) as e:
        print("FAIL  the catalogue cannot be read: %s" % e)
        print("1 failure(s)")
        sys.exit(1)
    if a.command == "build":
        build(cat)
        cat = load_catalog()
    fails, notes = check(cat, a.slipcurve, check_layout())
    for n in notes:
        print("note  " + n)
    for f in fails:
        print("FAIL  " + f)
    print("ok" if not fails else "%d failure(s)" % len(fails))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
