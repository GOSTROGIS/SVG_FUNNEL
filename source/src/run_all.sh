#!/bin/bash
# Renders every pilot symbol: 1024 still, 240 WebP still, 24-frame turntable packed to animated WebP.
B=/tmp/symbols-pilot/blender-5.3.0-linux-x64/blender
S=/tmp/symbols-pilot/src
O=/tmp/symbols-pilot/out
for k in "$@"; do
  $B -b --factory-startup -P $S/build.py -- $k still $O 2>&1 | grep -E "TIMING|Traceback|rror:" >> $O/log.txt
  $B -b --factory-startup -P $S/build.py -- $k turn $O/frames 2>&1 | grep -E "TIMING|Traceback|rror:" >> $O/log.txt
  python3 -I $S/pack.py $k >> $O/log.txt
done
echo DONE >> $O/log.txt
