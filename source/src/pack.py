import sys, os
from PIL import Image
k = sys.argv[1]; O = "/tmp/symbols-pilot/out"; N = 24
im = Image.open(f"{O}/{k}.png")
im.resize((240, 240), Image.LANCZOS).save(f"{O}/{k}_240.webp", "WEBP", quality=88, method=6)
names = [f"{O}/frames/{k}_{i:02d}.png" for i in range(N)]
fr = [Image.open(f) for f in names]
fr[0].save(f"{O}/{k}_turn.webp", "WEBP", save_all=True, append_images=fr[1:], duration=83, loop=0, quality=80, method=6)
for f in names: os.remove(f)   # intermediates
print("PACK", k, len(fr), os.path.getsize(f"{O}/{k}.png"), os.path.getsize(f"{O}/{k}_240.webp"), os.path.getsize(f"{O}/{k}_turn.webp"))
