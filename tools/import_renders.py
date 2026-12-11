"""Import finished renders and their product-source records.

    python3 tools/import_renders.py --out /tmp/symbols-pilot/out --specs /tmp/symbols-pilot/src/specs.json \
        --renderer "Blender 5.3.0 (02f0899d78e3), Cycles CPU, OpenImageDenoise" --run "pilot round 1, 2026-12-07" \
        [--styles trades layperson] [KEY ...]

For each key it expects, in --out:
  <key>.png        the 1024 px master. It is NOT copied: the PNG is too big to ship. It is encoded once
                   to svg/<div>/renders/<key>-still.webp (Pillow, WebP quality 90, method 6) and its
                   size and sha256 are recorded so the still can be traced to the master.
  <key>_240.webp   the small still, copied byte for byte to <key>-small.webp
  <key>_turn.webp  the turntable, copied byte for byte to <key>-turn.webp
With --layout r2 (the round 2 batch runner in renders/) it expects instead
  <key>.png, <key>-240.webp, <key>-turn.webp as above, and
  <key>-hero.png   the 1024 px opaque studio still. Like the master it is NOT copied: it is encoded once to
                   svg/<div>/renders/<key>-hero.webp (same encoder) and its size and sha256 are recorded.
--rig names the specs.json key of the studio rig the files were made with (_rig for round 1, _rig2 for round 2).
and in --specs the pipeline's record for the key (products, dim_sources). A key without a products list
with at least one URL, or without dim_sources, is refused: every render must carry its source.
Pixel sizes, frame counts and frame durations are read from the files, not typed.
The record goes into svg/<div>/symbols.json with its rig named by id; the rig itself is kept once in the
rigs table of catalog.json (common.save_catalog), so a render adds its own record and nothing more.
"""
import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from common import ROOT, KEY_RE, sha256, file_record, load_catalog, save_catalog, webp_info

STILL_QUALITY, STILL_METHOD = 90, 6


def split_sources(dim_sources):
    """Sort the pipeline's dim_sources lines by what they say about themselves. Nothing is reworded:
    a line that starts with "read" is read, "measured" is measured, a key naming NOT SOURCED is not sourced,
    a key naming APPROXIMATE or a line that starts with "approximate" is approximate (a value estimated where no
    source gives it), and anything else is kept under other, verbatim."""
    out = {"read": [], "measured": [], "approximate": [], "notSourced": [], "other": []}
    for what, note in dim_sources.items():
        n = str(note).strip().lower()
        if "approximate" in what.lower() or n.startswith("approximate"):
            out["approximate"].append({"what": what, "note": note})
        elif "not sourced" in what.lower():
            out["notSourced"].append({"what": what, "note": note})
        elif n.startswith("read"):
            out["read"].append({"what": what, "note": note})
        elif n.startswith("measured"):
            out["measured"].append({"what": what, "note": note})
        else:
            out["other"].append({"what": what, "note": note})
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--specs", required=True)
    ap.add_argument("--renderer", required=True, help="renderer and version, as the pipeline report states it")
    ap.add_argument("--run", required=True, help="which render run these files came from")
    ap.add_argument("--styles", nargs="+", default=["trades", "layperson"])
    ap.add_argument("--layout", choices=["r1", "r2"], default="r1", help="file names of the render run (see above)")
    ap.add_argument("--rig", default="_rig", help="specs.json key of the studio rig")
    ap.add_argument("keys", nargs="*")
    a = ap.parse_args()
    from PIL import Image, __version__ as pil_version

    out, specs_path = Path(a.out), Path(a.specs)
    specs = json.loads(specs_path.read_text(encoding="utf-8"))
    cat = load_catalog()
    keys = a.keys or sorted(p.name[:-4] for p in out.glob("*.png") if KEY_RE.match(p.name[:-4]))
    done = []
    for key in keys:
        sym = cat["symbols"].get(key)
        if not sym:
            sys.exit("%s: not a symbol of the catalogue" % key)
        spec = specs.get(key) or {}
        products = spec.get("products") or []
        if not products or not any(u.startswith("https://") for p in products for u in p.get("urls", [])):
            sys.exit("%s: the specs give no product with an https URL, so the render has no source" % key)
        if not spec.get("dim_sources"):
            sys.exit("%s: the specs give no dim_sources" % key)
        hero_png = None
        if a.layout == "r2":
            png, small, turn = out / (key + ".png"), out / (key + "-240.webp"), out / (key + "-turn.webp")
            hero_png = out / (key + "-hero.png")
        else:
            png, small, turn = out / (key + ".png"), out / (key + "_240.webp"), out / (key + "_turn.webp")
        for f in (png, small, turn) + ((hero_png,) if hero_png else ()):
            if not f.is_file():
                sys.exit("%s: %s is missing" % (key, f))
        folder = "svg/%s/renders" % sym["div"]
        (ROOT / folder).mkdir(parents=True, exist_ok=True)

        master = png.read_bytes()
        im = Image.open(png)
        im.load()
        still_path = "%s/%s-still.webp" % (folder, key)
        im.save(ROOT / still_path, "WEBP", quality=STILL_QUALITY, method=STILL_METHOD)
        small_path, turn_path = "%s/%s-small.webp" % (folder, key), "%s/%s-turn.webp" % (folder, key)
        (ROOT / small_path).write_bytes(small.read_bytes())
        (ROOT / turn_path).write_bytes(turn.read_bytes())

        def rec(path, **extra):
            r = file_record(path)
            info = webp_info((ROOT / path).read_bytes())
            r.update({"px": [info["width"], info["height"]], "frames": info["frames"]})
            if info["durations"]:
                r["frameMs"] = sorted(set(info["durations"]))
            r.update(extra)
            return r

        sym["render"] = {
            "styles": list(a.styles),
            "still": rec(still_path, madeFrom={"file": png.name, "px": list(im.size), "bytes": len(master),
                                               "sha256": sha256(master),
                                               "encoder": "Pillow %s WebP quality %d method %d" % (pil_version, STILL_QUALITY, STILL_METHOD)}),
            "small": rec(small_path, copiedFrom={"file": small.name, "sha256": sha256(small.read_bytes())}),
            "turn": rec(turn_path, copiedFrom={"file": turn.name, "sha256": sha256(turn.read_bytes())}),
        }
        if hero_png:
            hm = hero_png.read_bytes()
            him = Image.open(hero_png)
            him.load()
            hero_path = "%s/%s-hero.webp" % (folder, key)
            him.save(ROOT / hero_path, "WEBP", quality=STILL_QUALITY, method=STILL_METHOD)
            sym["render"]["hero"] = rec(hero_path, madeFrom={"file": hero_png.name, "px": list(him.size), "bytes": len(hm),
                                                         "sha256": sha256(hm),
                                                         "encoder": "Pillow %s WebP quality %d method %d" % (pil_version, STILL_QUALITY, STILL_METHOD)})
        sym["render"].update({
            "renderer": a.renderer,
            "run": a.run,
            "rig": specs.get(a.rig),
            "source": {
                "name": spec.get("name"),
                "builder": spec.get("builder"),
                "products": products,
                "dimSources": spec.get("dim_sources"),
                "values": split_sources(spec["dim_sources"]),
                "specsFile": specs_path.name,
                "specsModified": datetime.fromtimestamp(os.path.getmtime(specs_path), timezone.utc).replace(microsecond=0).isoformat(),
                "note": "products[].file names a copy kept by the render pipeline, not a file of this repository.",
            },
        })
        # A generic form is a plain envelope built from the maker's overall size, not the product's shape.
        # Its record is copied as the specs give it, so the catalogue and the site can say so on the render.
        if spec.get("generic"):
            sym["render"]["generic"] = spec["generic"]
        else:
            sym["render"].pop("generic", None)
        # An approximate render has one or more values estimated where no source gives them (Gabriel 2026-12-10:
        # approximate is fine when the metadata says so). The specs' approximate record is copied as given, and a
        # render whose dim_sources hold an approximate line without one is refused, so the flag is never lost.
        if spec.get("approximate"):
            sym["render"]["approximate"] = spec["approximate"]
        elif split_sources(spec["dim_sources"])["approximate"]:
            sys.exit("%s: dim_sources hold approximate values but the specs give no approximate record" % key)
        else:
            sym["render"].pop("approximate", None)
        done.append(key)
    save_catalog(cat)
    print("renders imported: %d (%s)" % (len(done), ", ".join(done)))


if __name__ == "__main__":
    main()
