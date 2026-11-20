#!/bin/bash
# 41 — Stage 5: what dump does `msopgen sim` want, and which model dir is 910B3?
set +e
VER=/usr/local/Ascend/cann-9.2.1/aarch64-linux
MS=/usr/local/Ascend/cann-9.2.1/python/site-packages/msopgen

echo "===== 1. simulator dirs ====="
ls $VER/simulator
echo "--- dav_2201/lib ---"
ls -la $VER/simulator/dav_2201/lib
echo "--- dav_2201 model json? ---"
find $VER/simulator/dav_2201 -maxdepth 2 -name '*.json' | head

echo
echo "===== 2. sim_const.py (dump file naming) ====="
sed -n '1,120p' $MS/simulator/sim_const.py

echo
echo "===== 3. env vars in camodel libs ====="
for f in $VER/simulator/dav_2201/lib/libruntime_camodel.so $VER/simulator/dav_2201/lib/libnpu_drv_camodel.so; do
  echo "--- $(basename $f) ---"
  strings -a "$f" 2>/dev/null | grep -E '^(ASCEND|CAMODEL|CM_)[A-Z0-9_]*$' | sort -u | head -30
done
echo "--- any *DUMP* strings ---"
strings -a $VER/simulator/dav_2201/lib/libruntime_camodel.so 2>/dev/null | grep -i dump | head -20
