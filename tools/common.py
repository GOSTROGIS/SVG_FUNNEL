"""Shared helpers for the SVG_FUNNEL tools. Standard library only, Pillow optional."""
import hashlib
import json
import re
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CATALOG = ROOT / "catalog.json"
STYLES = ("engineer", "trades", "layperson")
KEY_RE = re.compile(r"^(an|[0-9]{2})-[a-z0-9]+$")
SAFE_PATH = re.compile(r"^svg/(an|[0-9]{2})/[a-z0-9./-]+$")


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def file_record(path):
    """bytes and sha256 of one file in the repository, path relative to the repository root."""
    data = (ROOT / path).read_bytes()
    return {"path": path, "bytes": len(data), "sha256": sha256(data)}


FORMAT = "slipcurve-svg-funnel"
FORMAT_VERSION = 2
DIVISION_FORMAT = "slipcurve-svg-funnel-division"
PART_LIMIT = 960 * 1024     # a division's symbols go into a further part file before one would pass this
DIV_FILE_RE = re.compile(r"^svg/(an|[0-9]{2})/symbols(-[0-9]+)?\.json$")


def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def rig_id(rig):
    """A rig's id is made from its content, so the same rig always gets the same id and an edited rig a new one."""
    return "rig-" + sha256(canonical(rig))[:12]


def load_catalog():
    """The whole catalogue in one dict, as catalog.json held it before the split (format version 1):
    every symbol under "symbols", every render with its rig written out in full. On disk (version 2)
    catalog.json is an index: the rigs table once, and per division the files that hold its symbols.
    A version 1 file is still read, so an old checkout can be migrated by a load and a save."""
    cat = json.loads(CATALOG.read_text(encoding="utf-8"))
    if cat.get("formatVersion") == 1 and "symbols" in cat:
        return cat
    rigs = cat.pop("rigs", {}) or {}
    symbols = {}
    for div, d in (cat.get("divisions") or {}).items():
        for f in d.pop("files", []) or []:
            part = json.loads((ROOT / f["path"]).read_text(encoding="utf-8"))
            for key, sym in part["symbols"].items():
                r = sym.get("render")
                if r and isinstance(r.get("rig"), str):
                    if r["rig"] not in rigs:
                        raise ValueError("%s: rig %s is not in the rigs table" % (key, r["rig"]))
                    r["rig"] = json.loads(json.dumps(rigs[r["rig"]]))
                symbols[key] = sym
    cat["symbols"] = symbols
    return cat


def _symbol_lines(symbols):
    keys = sorted(symbols)
    return ["  %s: %s%s" % (json.dumps(k), json.dumps(symbols[k], ensure_ascii=False, separators=(",", ":")),
                            "," if j < len(keys) - 1 else "") for j, k in enumerate(keys)]


def _division_text(div, symbols):
    head = '{\n "format": %s,\n "formatVersion": %d,\n "division": %s,\n "symbols": {' % (
        json.dumps(DIVISION_FORMAT), FORMAT_VERSION, json.dumps(div))
    return "\n".join([head] + _symbol_lines(symbols) + [" }", "}"]) + "\n"


def _parts(div, symbols):
    """The division's symbols in key order, cut into parts so no part file passes PART_LIMIT."""
    parts, cur = [], {}
    for key in sorted(symbols):
        trial = dict(cur, **{key: symbols[key]})
        if cur and len(_division_text(div, trial).encode("utf-8")) > PART_LIMIT:
            parts.append(cur)
            cur = {key: symbols[key]}
        else:
            cur = trial
    parts.append(cur)
    return parts


def save_catalog(cat):
    """Write the split layout from the whole-catalogue dict that load_catalog() gives:
    svg/<div>/symbols.json (and symbols-2.json and on, only when a division outgrows one file) holds
    each division's symbol records, one symbol per line, each render naming its rig by id;
    catalog.json holds everything else, the rigs table, and per division its files' path, bytes and sha256."""
    divisions = cat.get("divisions") or {}
    by_div = {div: {} for div in divisions}
    rigs = {}
    for key, sym in cat.get("symbols", {}).items():
        div = sym.get("div")
        if div not in by_div:
            raise ValueError("%s: division %r is not listed, so the symbol has no file to go in" % (key, div))
        r = sym.get("render")
        if r and isinstance(r.get("rig"), dict):
            rid = rig_id(r["rig"])
            rigs[rid] = r["rig"]
            sym = dict(sym, render=dict(r, rig=rid))
        by_div[div][key] = sym
    files = {}
    written = set()
    for div, syms in by_div.items():
        files[div] = []
        for n, part in enumerate(_parts(div, syms)):
            path = "svg/%s/symbols%s.json" % (div, "" if n == 0 else "-%d" % (n + 1))
            data = _division_text(div, part).encode("utf-8")
            (ROOT / path).parent.mkdir(parents=True, exist_ok=True)
            (ROOT / path).write_bytes(data)
            written.add(path)
            files[div].append({"path": path, "bytes": len(data), "sha256": sha256(data)})
    for f in (ROOT / "svg").glob("*/symbols*.json"):
        rel = f.relative_to(ROOT).as_posix()
        if DIV_FILE_RE.match(rel) and rel not in written:
            f.unlink()
    index = {}
    for k, v in cat.items():
        if k == "symbols":
            continue
        if k == "formatVersion":
            v = FORMAT_VERSION
        if k == "divisions":
            index["rigs"] = {rid: rigs[rid] for rid in sorted(rigs)}
            v = {div: dict(d, files=files[div]) for div, d in v.items()}
        index[k] = v
    lines = ["{"]
    keys = list(index)
    for i, k in enumerate(keys):
        body = json.dumps(index[k], indent=1, ensure_ascii=False).replace("\n", "\n ")
        lines.append(" %s: %s%s" % (json.dumps(k), body, "," if i < len(keys) - 1 else ""))
    lines.append("}")
    CATALOG.write_text("\n".join(lines) + "\n", encoding="utf-8")


def webp_info(data):
    """Width, height, frame count and per-frame durations (ms) read from the WebP container itself.
    Returns None when the bytes are not a WebP file."""
    if len(data) < 16 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        return None
    pos, width, height, frames, durations = 12, None, None, 0, []
    while pos + 8 <= len(data):
        tag, size = data[pos:pos + 4], struct.unpack("<I", data[pos + 4:pos + 8])[0]
        body = data[pos + 8:pos + 8 + size]
        if tag == b"VP8X":
            width = 1 + int.from_bytes(body[4:7], "little")
            height = 1 + int.from_bytes(body[7:10], "little")
        elif tag == b"VP8 " and width is None:
            width = struct.unpack("<H", body[6:8])[0] & 0x3FFF
            height = struct.unpack("<H", body[8:10])[0] & 0x3FFF
        elif tag == b"VP8L" and width is None:
            bits = int.from_bytes(body[1:5], "little")
            width, height = (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
        elif tag == b"ANMF":
            frames += 1
            durations.append(int.from_bytes(body[12:15], "little"))
        pos += 8 + size + (size & 1)
    return {"width": width, "height": height, "frames": frames or 1, "durations": durations}


def inner_art(data, prefix, suffix):
    """The artwork string inside a symbol SVG file, as bytes. ValueError when the file is not framed by
    the catalogue's svgWrap."""
    pre, suf = prefix.encode("utf-8"), suffix.encode("utf-8")
    if not data.startswith(pre) or not data.endswith(suf) or len(data) < len(pre) + len(suf):
        raise ValueError("not framed by svgWrap")
    return data[len(pre):len(data) - len(suf)]
