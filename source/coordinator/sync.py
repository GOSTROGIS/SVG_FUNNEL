"""Sync between the cloud workspace /tmp/symbols-pilot and the PC kit (staged copies under /mnt/user-data/uploads).
  pull: PC-done items -> copy renders into /tmp/symbols-pilot/renders, mark done in the cloud manifest
  push: write /mnt/user-data/outputs/kit/src/{manifest.json,specs.json,build.py} for committing to the PC
"""
import json, os, shutil, sys, re
CL = "/tmp/symbols-pilot"; UP = "/mnt/user-data/uploads/WORK/svg-render-kit"; OUT = "/mnt/user-data/outputs/kit/src"
SUF = (".png", "-240.webp", "-hero.png", "-hero-960.webp", "-turn.webp")
def J(p): return json.load(open(p, encoding="utf-8"))
def W(p, m):
    t = p + ".tmp"; json.dump(m, open(t, "w", encoding="utf-8"), indent=1); os.replace(t, p)
def pull():
    pc = J(f"{UP}/src/manifest.json"); n = []
    cm = J(f"{CL}/src/manifest.json")
    for k, it in pc["items"].items():
        if it.get("status") != "done": continue
        if cm["items"].get(k, {}).get("status") == "done": continue
        if not all(os.path.exists(f"{UP}/renders/{k}{s}") for s in SUF): continue
        for s in SUF: shutil.copy2(f"{UP}/renders/{k}{s}", f"{CL}/renders/{k}{s}")
        n.append(k)
    if n:
        cm = J(f"{CL}/src/manifest.json")       # fresh read right before the write
        for k in n:
            c = cm["items"].setdefault(k, pc["items"][k]); p = pc["items"][k]
            for f in ("status", "outputs", "bytes", "rendered", "times"): 
                if f in p: c[f] = p[f]
            c["machine"] = "gabriel-pc"
        W(f"{CL}/src/manifest.json", cm)
    print("pulled", n)
def push():
    os.makedirs(OUT, exist_ok=True)
    pc = J(f"{UP}/src/manifest.json"); cm = J(f"{CL}/src/manifest.json"); add = []
    for k, it in cm["items"].items():
        if k not in pc["items"] or (pc["items"][k].get("status") == "todo" and it.get("status") in ("ready", "done")):
            pc["items"][k] = it; add.append(k)
    W(f"{OUT}/manifest.json", pc)
    W(f"{OUT}/manifest-add.json", {"items": {k: pc["items"][k] for k in add}})
    shutil.copy2(f"{CL}/src/specs.json", f"{OUT}/specs.json")
    s = open(f"{CL}/src/build.py").read()
    if "# PC kit:" not in s:
        old = 'c = scn.cycles; c.device = "CPU"; c.use_denoising = True'
        blk = open("/tmp/pckit/pcblock.txt").read()
        assert s.count(old) == 1, "build.py device line changed"
        s = s.replace(old, old + "\n" + blk)
        s = re.sub(r'r\.threads_mode = "FIXED"; r\.threads = \d+', 'r.threads_mode = "AUTO"', s)
        if not s.startswith("import os"): s = "import os\n" + s
    open(f"{OUT}/build.py", "w").write(s)
    print("push adds", add)
{"pull": pull, "push": push}[sys.argv[1]]()
