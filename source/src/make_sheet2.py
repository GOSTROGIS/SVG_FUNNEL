"""Round 2 review sheet: round 1 still vs round 2 still and turntable, plus current library art, per symbol.
Writes sheet.html (self-contained, data URIs). Render sheet.png with headless Chrome afterwards."""
import base64, io, json, os, re
from PIL import Image
R = "/tmp/symbols-pilot"; SEMI = chr(59)
S = json.load(open(f"{R}/src/specs.json")); CUR = json.load(open(f"{R}/src/current_art.json"))
MAN = json.load(open(f"{R}/src/manifest.json"))["items"]
T1 = {}
for line in open(f"{R}/out/log.txt"):
    m = re.match(r"TIMING (\S+) still build=[\d.]+s render=([\d.]+)s", line)
    if m: T1.setdefault(m.group(1), {})["still"] = float(m.group(2))
    m = re.match(r"TIMING (\S+) turn frames=\d+ render=([\d.]+)s", line)
    if m: T1.setdefault(m.group(1), {})["turn"] = float(m.group(2))
def esc(s): return str(s or "").replace("&", "&amp" + SEMI).replace("<", "&lt" + SEMI).replace(">", "&gt" + SEMI)
def uri(b, mime): return f"data:{mime}{SEMI}base64," + base64.b64encode(b).decode()
def still(path):
    im = Image.open(path).resize((360, 360), Image.LANCZOS); buf = io.BytesIO(); im.save(buf, "WEBP", quality=88, method=6)
    return uri(buf.getvalue(), "image/webp")
def svg(inner, cls): return f'<svg class="{cls}" viewBox="0 0 54 48" xmlns="http://www.w3.org/2000/svg">{inner}</svg>'
def rule(sel, *d): return sel + "{" + SEMI.join(d) + "}"
CSS = "\n".join([rule("body", "margin:0", "background:#14171c", "color:#d6dbe3", "font:14px/1.45 system-ui,sans-serif"),
    rule("h1", "font-size:20px", "margin:0", "padding:18px 24px 4px"), rule("p.lead", "margin:0", "padding:0 24px 12px", "color:#8d96a5", "max-width:1150px"),
    rule(".card", "background:#1b1f26", "border:1px solid #2a303a", "border-radius:10px", "margin:12px 24px", "padding:12px 14px"),
    rule("header", "display:flex", "gap:12px", "align-items:baseline", "margin-bottom:8px"), rule(".key", "font-family:monospace", "color:#7fb4ff"),
    rule(".nm", "font-weight:600"), rule(".csi", "color:#8d96a5", "margin-left:auto"),
    rule(".row", "display:flex", "gap:12px", "align-items:flex-start", "flex-wrap:wrap"), rule("figure", "margin:0", "text-align:center"),
    rule("figcaption", "font-size:11.5px", "color:#8d96a5", "margin-top:3px"),
    rule(".big img,.big div.none", "width:230px", "height:230px", "background:radial-gradient(#2a303a,#1b1f26 70%)", "border-radius:8px"),
    rule(".big div.none", "display:flex", "align-items:center", "justify-content:center", "color:#5d6675"),
    rule(".cur", "display:grid", "grid-template-columns:repeat(3,96px)", "gap:8px"),
    rule(".cur svg", "width:96px", "height:96px", "background:#232832", "border-radius:6px"), rule("svg.eng", "color:#d6dbe3"),
    rule(".src", "font-size:12px", "margin-top:8px", "color:#b8c0cc"), rule(".src ul", "margin:0", "padding-left:18px"),
    rule("a", "color:#7fb4ff", "word-break:break-all")])
cards = []
for k, it in MAN.items():
    if it["status"] != "done": continue
    sp, cu, t2 = S[k], CUR.get(k, {}), it.get("times", {}); t1 = T1.get(k)
    r1 = (f'<figure class="big"><img src="{still(f"{R}/out/{k}.png")}"><figcaption>Round 1 still, {t1["still"]:.0f} s</figcaption></figure>'
          if t1 and os.path.exists(f"{R}/out/{k}.png") else '<figure class="big"><div class="none">new in round 2</div><figcaption>Round 1: none</figcaption></figure>')
    r2 = f'<figure class="big"><img src="{still(f"{R}/renders/{k}.png")}"><figcaption>Round 2 still, {t2.get("still_s", 0):.0f} s</figcaption></figure>'
    tt = f'<figure class="big"><img src="{uri(open(f"{R}/renders/{k}-turn.webp", "rb").read(), "image/webp")}"><figcaption>Round 2 turntable, {t2.get("turn_s", 0):.0f} s</figcaption></figure>'
    hero = f'<figure class="big"><img src="{still(f"{R}/renders/{k}-hero.png")}"><figcaption>Round 2 hero on studio sweep, {t2.get("hero_s", 0):.0f} s</figcaption></figure>'
    art = cu.get("art", {})
    cur = "".join(f'<figure>{svg(art.get(s, ""), "eng" if s == "engineer" else "art")}<figcaption>Current {s}</figcaption></figure>' for s in ("trades", "layperson", "engineer"))
    prods = "".join(f'<li><b>{esc(p["mfr"])} {esc(p["cat"])}</b>: {esc(p["desc"])}<br>' + " ".join(f'<a href="{esc(u)}">{esc(u.split("//")[1][:90])}</a>' for u in p["urls"]) + "</li>" for p in sp["products"])
    dims = "".join(f"<li><i>{esc(a)}</i>: {esc(b)}</li>" for a, b in sp["dim_sources"].items())
    cards.append(f'<section class="card"><header><span class="key">{k}</span><span class="nm">{esc(it["name"])}: {esc(sp["name"])}</span><span class="csi">CSI {esc(cu.get("csi", ""))}</span></header>'
                 f'<div class="row">{r1}{r2}{hero}{tt}<div class="cur">{cur}</div></div><div class="src"><ul>{prods}</ul><ul>{dims}</ul></div></section>')
html = (f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>SlipCurve symbol renders, round 2</title><style>{CSS}</style></head><body>'
        '<h1>Photoreal symbols, round 2: hero product rig</h1><p class="lead">Same measured geometry as round 1. Round 2 changes the camera (135 mm, 32/16 deg 3/4 hero angle), light and shading: '
        'large soft key and fill, two strip rim lights tracing the silhouette, overhead softbox, shader micro-bevels on every edge, thermoplastic subsurface + sheen + clear coat + fine texture, '
        'orange-peel enamel, anisotropic brushed plated steel, galvanised spangle, frosted acrylic transmission, clean contact shadow (transparent still), dark studio sweep with soft floor reflection (hero), '
        'AgX Punchy, controlled depth of field, 64 spp adaptive + OpenImageDenoise, eased turntables. Blender 5.3.0 Cycles CPU on 2 shared cores. '
        'Values listed under NOT SOURCED are rendering choices.</p>' + "".join(cards) + "</body></html>")
open(f"{R}/sheet.html", "w").write(html); print("sheet.html", len(cards), "cards", os.path.getsize(f"{R}/sheet.html"))
