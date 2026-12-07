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


def load_catalog():
    return json.loads(CATALOG.read_text(encoding="utf-8"))


def save_catalog(cat):
    """Top-level fields are indented. Each symbol is one line, so a diff shows one line per changed symbol
    and the file stays small enough for SlipCurve to read on every visit."""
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
