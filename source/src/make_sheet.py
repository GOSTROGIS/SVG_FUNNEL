"""Build sheet.html (self-contained, data URIs) from the pilot renders, spec records and current art."""
import base64, io, json, os, re
from PIL import Image

ROOT = "/tmp/symbols-pilot"
SPECS = json.load(open(f"{ROOT}/src/specs.json"))
CUR = json.load(open(f"{ROOT}/src/current_art.json"))
SEMI = chr(59)
TIMES = {}
for line in open(f"{ROOT}/out/log.txt"):
    m = re.match(r"TIMING (\S+) still build=([\d.]+)s render=([\d.]+)s", line)
    if m: TIMES.setdefault(m.group(1), {})["still"] = float(m.group(3))
    m = re.match(r"TIMING (\S+) turn frames=(\d+) render=([\d.]+)s", line)
    if m: TIMES.setdefault(m.group(1), {})["turn"] = float(m.group(3))
KEYS = ["26-recep", "26-gfci", "26-sw1", "26-discf", "26-panel", "26-troffer"]

def b64(path, mime):
    return f"data:{mime}{SEMI}base64," + base64.b64encode(open(path, "rb").read()).decode()

def still_480(k):
    im = Image.open(f"{ROOT}/out/{k}.png").resize((480, 480), Image.LANCZOS)
    buf = io.BytesIO(); im.save(buf, "WEBP", quality=88, method=6)
    return f"data:image/webp{SEMI}base64," + base64.b64encode(buf.getvalue()).decode()

def esc(s): return (s or "").replace("&", "&amp" + SEMI).replace("<", "&lt" + SEMI).replace(">", "&gt" + SEMI)

def rule(sel, *decl): return sel + "{" + SEMI.join(decl) + "}"

CSS = "\n".join([
    rule("body", "margin:0", "background:#14171c", "color:#d6dbe3", "font:14px/1.45 system-ui,Segoe UI,Roboto,sans-serif"),
    rule("h1", "font-size:20px", "margin:0", "padding:18px 24px 4px"),
    rule("p.lead", "margin:0", "padding:0 24px 14px", "color:#8d96a5", "max-width:1100px"),
    rule(".card", "background:#1b1f26", "border:1px solid #2a303a", "border-radius:10px", "margin:14px 24px", "padding:14px 16px"),
    rule("header", "display:flex", "gap:12px", "align-items:baseline", "margin-bottom:10px"),
    rule(".key", "font-family:ui-monospace,monospace", "color:#7fb4ff"),
    rule(".nm", "font-weight:600", "font-size:16px"), rule(".csi", "color:#8d96a5", "margin-left:auto"),
    rule(".row", "display:flex", "gap:14px", "align-items:flex-start", "flex-wrap:wrap"),
    rule("figure", "margin:0", "text-align:center"), rule("figcaption", "font-size:11.5px", "color:#8d96a5", "margin-top:4px"),
    rule(".big img", "width:300px", "height:300px", "background:radial-gradient(#2a303a,#1b1f26 70%)", "border-radius:8px"),
    rule(".cur", "display:grid", "grid-template-columns:repeat(2,140px)", "gap:10px"),
    rule(".cur img.small,.cur svg.art", "width:120px", "height:120px", "background:#232832", "border-radius:6px"),
    rule("svg.eng", "color:#d6dbe3"),
    rule(".src", "font-size:12.5px", "margin-top:10px", "color:#b8c0cc"),
    rule(".src h4", "margin:8px 0 2px", "font-size:12.5px", "color:#d6dbe3"),
    rule(".src ul", "margin:0", "padding-left:18px"), rule("a", "color:#7fb4ff", "word-break:break-all")])

def svg(inner, cls):
    return f'<svg class="{cls}" viewBox="0 0 54 48" xmlns="http://www.w3.org/2000/svg">{inner}</svg>'

cards = []
for k in KEYS:
    S, C = SPECS[k], CUR[k]
    t = TIMES.get(k, {})
    prods = "".join(
        f'<li><b>{esc(p["mfr"])} {esc(p["cat"])}</b>: {esc(p["desc"])}<br>' +
        " ".join(f'<a href="{esc(u)}">{esc(u.split("//")[1][:80])}</a>' for u in p["urls"]) + "</li>"
        for p in S["products"])
    dims = "".join(f"<li><i>{esc(a)}</i>: {esc(b)}</li>" for a, b in S["dim_sources"].items())
    cards.append(f"""
<section class="card">
  <header><span class="key">{k}</span> <span class="nm">{esc(C['name'])}: {esc(S['name'])}</span> <span class="csi">CSI {C['csi']}</span></header>
  <div class="row">
    <figure class="big"><img src="{still_480(k)}" alt="{k} still"><figcaption>Still, 1024 px source, {t.get('still', 0):.0f} s</figcaption></figure>
    <figure class="big"><img src="{b64(f'{ROOT}/out/{k}_turn.webp', 'image/webp')}" alt="{k} turntable"><figcaption>Turntable, 24 frames at 320 px, {t.get('turn', 0):.0f} s</figcaption></figure>
    <div class="cur">
      <figure><img class="small" src="{b64(f'{ROOT}/out/{k}_240.webp', 'image/webp')}"><figcaption>New 240 px WebP</figcaption></figure>
      <figure>{svg(C['art']['trades'], 'art')}<figcaption>Current trades ({esc(C['artSrc']['trades'])})</figcaption></figure>
      <figure>{svg(C['art']['layperson'], 'art')}<figcaption>Current layperson ({esc(C['artSrc']['layperson'])})</figcaption></figure>
      <figure>{svg(C['art']['engineer'], 'art eng')}<figcaption>Engineer plan symbol (kept)</figcaption></figure>
    </div>
  </div>
  <div class="src"><h4>Products modelled</h4><ul>{prods}</ul><h4>Where each value came from</h4><ul>{dims}</ul></div>
</section>""")

html = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>SlipCurve symbol renders, pilot (Division 26)</title>
<style>{CSS}</style></head><body>
<h1>Photoreal symbol pilot: six Division 26 symbols</h1>
<p class="lead">Blender 5.3.0 Cycles (CPU, OpenImageDenoise), one studio rig and one 3/4 camera for every item, transparent background.
Models are built procedurally from the cited manufacturer documents. Values listed under NOT SOURCED are rendering choices and are named per item.</p>
{''.join(cards)}
</body></html>"""
open(f"{ROOT}/sheet.html", "w").write(html)
print("sheet.html", os.path.getsize(f"{ROOT}/sheet.html"))
