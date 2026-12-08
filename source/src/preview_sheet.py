# Composite one or more RGBA renders over a dark card for quick visual review (writes a small JPEG).
import sys
from PIL import Image
paths, out = sys.argv[1:-1], sys.argv[-1]
tiles = []
for p in paths:
    im = Image.open(p).convert("RGBA").resize((400, 400), Image.LANCZOS)
    bg = Image.new("RGBA", im.size, (40, 44, 52, 255)); bg.alpha_composite(im); tiles.append(bg.convert("RGB"))
sh = Image.new("RGB", (400 * len(tiles), 400)); [sh.paste(t, (400 * i, 0)) for i, t in enumerate(tiles)]
sh.save(out, quality=85)
