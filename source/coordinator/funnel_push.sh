#!/bin/bash
# usage: funnel_push.sh "commit subject" key1 key2 ...
set -e; subj="$1"; shift; cd /home/claude/svg_funnel
for k in "$@"; do python3 tools/import_renders.py --out /tmp/symbols-pilot/renders --specs /tmp/symbols-pilot/src/specs.json --layout r2 --rig _rig2 --renderer "Blender Cycles on Gabriel's PC (batch runner copy of build.py with the PC kit GPU probe; Blender 5.3.0 windows-x64, device not recorded by the run), OpenImageDenoise, AgX view transform, look AgX - Punchy, exposure 1.9" --run "Round 2b on machine gabriel-pc, 2026-12-07" "$k" | tail -1; done
python3 tools/catalog.py check | tail -1; rm -rf tools/__pycache__
git add -A catalog.json svg
git commit -q -m "$subj

Rendered on Gabriel's PC with the round 2b rig, exposure 1.9. Keys: $*

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_01SemKtbYYpRtRfqEz9iDeYi"
git -c push.negotiate=true push -q origin main 2>&1 | grep -iv "negotiat\|moved\|location" || true
git log --oneline -1
