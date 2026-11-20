#!/bin/bash
# Locate the authoritative AscendC Gather / Gatherb / GatherMask signatures and their offset units.
for R in /usr/local/Ascend/cann-9.2.1 /usr/local/Ascend/ascend-toolkit/latest; do
  echo "== root: $R =="
  [ -d "$R" ] || { echo missing; continue; }
  H=$(find $R -name 'kernel_operator_vec_gather*.h' 2>/dev/null | head -5)
  echo "-- candidates:"; echo "$H"
  for f in $H; do
    echo "===== $f ($(wc -l < $f) lines) ====="
    grep -n -i "byte\|字节\|单位\|element\|元素" $f | head -40
  done
done
echo "== signature lines =="
grep -rn -A6 "inline void Gather(" /usr/local/Ascend/cann-9.2.1 --include=kernel_operator_vec_gather_intf.h 2>/dev/null | head -60
grep -rn -A6 "inline void Gatherb(" /usr/local/Ascend/cann-9.2.1 --include=kernel_operator_vec_gather_intf.h 2>/dev/null | head -60
