"""Resumable batch renderer for the SlipCurve photoreal symbol library.

Usage (system python3, run from anywhere):
  python3 -I /tmp/symbols-pilot/src/batch.py                 # render every manifest item whose status is "ready"
  python3 -I /tmp/symbols-pilot/src/batch.py --only 26-recep,26-gfci
  python3 -I /tmp/symbols-pilot/src/batch.py --limit 2       # stop after two items (fits a 10-minute foreground call)
  python3 -I /tmp/symbols-pilot/src/batch.py --force 26-recep # re-render one item from scratch
  python3 -I /tmp/symbols-pilot/src/batch.py --status        # print the manifest summary and exit

Manifest: src/manifest.json, one entry per symbol: id, name, class, product (manufacturer + catalogue numbers),
sources (URLs), status (todo = needs sourcing/modelling, ready = specs.json entry exists, done, failed, skip),
outputs and timings. Statuses are changed by hand or by this script only.

Resumability: every step writes to a .part file and renames it, the manifest is rewritten atomically after each
step, the still and the turntable are separate steps, and turntable frames already on disk are not re-rendered.
Kill the process at any moment and run it again: finished files are kept, the next item continues where it stopped.
A lock file (renders/.lock with the pid) keeps a second runner (and a second Blender) from starting.
Outputs (renders/, lowercase kebab-case): <id>.png 1024 px RGBA master (transparent, contact shadow in alpha), <id>-240.webp,
<id>-hero.png 1024 px opaque hero on the dark studio sweep (with floor reflection), <id>-hero-960.webp, <id>-turn.webp (24 eased frames, 320 px).
Per-item timings go to renders/batch_log.jsonl.
"""
import json, os, subprocess, sys, time
from PIL import Image

ROOT = "/tmp/symbols-pilot"; SRC = f"{ROOT}/src"; OUT = f"{ROOT}/renders"; FR = f"{OUT}/_frames"
BLENDER = f"{ROOT}/blender-5.3.0-linux-x64/blender"
MAN = f"{SRC}/manifest.json"; LOG = f"{OUT}/batch_log.jsonl"; LOCK = f"{OUT}/.lock"
N_FRAMES = 24

def load(): return json.load(open(MAN))
def save(m, key=None):
    """Atomic write. With key, re-read the file and replace only that item, so hand edits made while a run is
    in progress (new items, status changes) are never lost."""
    if key is not None:
        disk = load(); disk["items"][key] = m["items"][key]; m = disk
    tmp = MAN + ".tmp"; json.dump(m, open(tmp, "w"), indent=1); os.replace(tmp, MAN)
def log(rec):
    with open(LOG, "a") as f: f.write(json.dumps(rec) + "\n"); f.flush(); os.fsync(f.fileno())

def blender(key, mode, outdir):
    t = time.time()
    p = subprocess.run([BLENDER, "-b", "--factory-startup", "-P", f"{SRC}/build.py", "--", key, mode, outdir],
                       capture_output=True, text=True)
    lines = [l for l in (p.stdout + p.stderr).splitlines() if "TIMING" in l or "Traceback" in l or "Error:" in l]
    if p.returncode != 0 or any("Traceback" in l for l in lines):
        raise RuntimeError(f"blender {key} {mode} failed: " + " | ".join(lines[-5:]))
    return round(time.time() - t, 1)

def render_item(key, it, m):
    o = {"still": f"{OUT}/{key}.png", "web": f"{OUT}/{key}-240.webp", "hero": f"{OUT}/{key}-hero.png",
         "heroweb": f"{OUT}/{key}-hero-960.webp", "turn": f"{OUT}/{key}-turn.webp"}
    tm = it.setdefault("times", {})
    if not os.path.exists(o["still"]):
        tm["still_s"] = blender(key, "still", OUT)
        im = Image.open(o["still"]); im.save(o["still"] + ".part", "PNG", optimize=True, compress_level=9)
        os.replace(o["still"] + ".part", o["still"]); save(m, key)
        log({"id": key, "step": "still", "s": tm["still_s"], "t": time.time()})
    if not os.path.exists(o["web"]):
        Image.open(o["still"]).resize((240, 240), Image.LANCZOS).save(o["web"] + ".part", "WEBP", quality=88, method=6)
        os.replace(o["web"] + ".part", o["web"])
    if not os.path.exists(o["hero"]):
        tm["hero_s"] = blender(key, "hero", OUT)
        im = Image.open(o["hero"]); im.save(o["hero"] + ".part", "PNG", optimize=True, compress_level=9)
        os.replace(o["hero"] + ".part", o["hero"]); save(m, key)
        log({"id": key, "step": "hero", "s": tm["hero_s"], "t": time.time()})
    if not os.path.exists(o["heroweb"]):
        Image.open(o["hero"]).resize((960, 960), Image.LANCZOS).save(o["heroweb"] + ".part", "WEBP", quality=90, method=6)
        os.replace(o["heroweb"] + ".part", o["heroweb"])
    if not os.path.exists(o["turn"]):
        os.makedirs(FR, exist_ok=True)
        tm["turn_s"] = round(tm.get("turn_s_partial", 0) + blender(key, "turn", FR), 1); tm.pop("turn_s_partial", None)
        names = [f"{FR}/{key}-f{i:02d}.png" for i in range(N_FRAMES)]
        missing = [n for n in names if not os.path.exists(n)]
        if missing: raise RuntimeError(f"{key}: {len(missing)} turntable frames missing")
        fr = [Image.open(n) for n in names]
        fr[0].save(o["turn"] + ".part", "WEBP", save_all=True, append_images=fr[1:], duration=83, loop=0, quality=80, method=6)
        os.replace(o["turn"] + ".part", o["turn"])
        for n in names: os.remove(n)          # intermediates created by this runner, deleted by name
        log({"id": key, "step": "turn", "s": tm["turn_s"], "t": time.time()})
    it["outputs"] = {k: os.path.relpath(v, ROOT) for k, v in o.items()}
    it["bytes"] = {k: os.path.getsize(v) for k, v in o.items()}
    it["status"] = "done"; it["rendered"] = time.strftime("%Y-%m-%d %H:%M:%S"); save(m, key)
    log({"id": key, "step": "done", "still_s": tm.get("still_s"), "hero_s": tm.get("hero_s"), "turn_s": tm.get("turn_s"), "t": time.time()})

def main(a):
    os.makedirs(OUT, exist_ok=True)
    if "--status" in a:
        m = load(); c = {}
        for k, it in m["items"].items(): c[it["status"]] = c.get(it["status"], 0) + 1
        print(c); [print(k, it["status"], it.get("times", {})) for k, it in m["items"].items() if it["status"] != "todo"]; return
    if os.path.exists(LOCK):
        pid = int(open(LOCK).read() or 0)
        if pid and os.path.exists(f"/proc/{pid}"): sys.exit(f"another runner is active (pid {pid})")
    open(LOCK, "w").write(str(os.getpid()))
    try:
        m = load()
        only = a[a.index("--only") + 1].split(",") if "--only" in a else None
        force = a[a.index("--force") + 1].split(",") if "--force" in a else []
        limit = int(a[a.index("--limit") + 1]) if "--limit" in a else 10**6
        for k in force:
            for suf in (".png", "-240.webp", "-hero.png", "-hero-960.webp", "-turn.webp"):
                f = f"{OUT}/{k}{suf}"
                if os.path.exists(f): os.remove(f)
            m["items"][k]["status"] = "ready"; m["items"][k].pop("times", None)
        save(m); n = 0
        for k in list(m["items"]):
            m = load(); it = m["items"].get(k)   # fresh read: picks up edits made during the run
            if it is None: continue
            if n >= limit: break
            if only and k not in only: continue
            if it["status"] not in ("ready", "failed"): continue
            print("render", k, flush=True)
            try: render_item(k, it, m); n += 1
            except Exception as e:
                it["status"] = "failed"; it["error"] = str(e)[:500]; save(m, k); log({"id": k, "step": "failed", "err": str(e)[:500]})
                print("FAILED", k, e, flush=True)
    finally:
        if os.path.exists(LOCK): os.remove(LOCK)

if __name__ == "__main__": main(sys.argv[1:])
