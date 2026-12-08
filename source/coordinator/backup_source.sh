#!/bin/bash
# Copy the render source into SVG_FUNNEL/source, with specs.json split by division to stay under the 1 MiB file cap.
set -e
cd /home/claude/svg_funnel && git pull -q
cp -r /tmp/symbols-pilot/src/. source/src/ && rm -rf source/src/__pycache__ source/src/specs.json
mkdir -p source/src/specs && rm -f source/src/specs/*.json
python3 -I - <<'PY'
import json, collections
s=json.load(open("/tmp/symbols-pilot/src/specs.json")); g=collections.defaultdict(dict)
for k,v in s.items(): g[k.split("-")[0] if "-" in k else "_meta"][k]=v
for d,v in g.items(): json.dump(v,open(f"source/src/specs/{d}.json","w"),indent=1)
print(len(s),"specs in",len(g),"files")
PY
cp /mnt/user-data/outputs/kit/src/batch.py source/pc-kit/batch.py
cp /tmp/pckit/*.txt /tmp/pckit/jz-palette.json /tmp/pckit/backup_source.sh source/coordinator/
(cd /tmp/symbols-pilot/specs && ls) > source/specs-index.txt
python3 tools/catalog.py check | tail -2
