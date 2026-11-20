#!/bin/bash
# v286 探针图案逐槽核验：row0 == 0 且 row1 == -1（全槽）
set -u
OUT=/mnt/workspace/radius_ut/out
echo "=== 检查开始 ==="
for tag in big_bn4 k8_bn4 m3x2_bn2 sb1x1_bn4 x1y2_bn2 big_bn40 c1shape_bn1; do
  f="$OUT/$tag.out.txt"
  echo "== $tag =="
  if [ ! -f "$f" ]; then echo "  MISSING $f"; continue; fi
  awk '
    /^CASE/ { for (q = 1; q <= NF; q++) { split($q, a, "="); v[a[1]] = a[2] } ; next }
    $1 == "SLOT" {
      s = $2; r0 = $3; r1 = $4
      if (r0 != 0)  { b0++; if (b0 <= 3) printf "  BAD row0 slot=%d got=%d\n", s, r0 }
      if (r1 != -1) { b1++; if (b1 <= 3) printf "  BAD row1 slot=%d got=%d\n", s, r1 }
      if (r0 == 0 && r1 == -1) nok++
      tot++
    }
    END { printf "  slots=%d both_ok=%d  VIOL row0=%d row1=%d\n", tot + 0, nok + 0, b0 + 0, b1 + 0 }' "$f"
  echo
done
echo "=== 检查结束 ==="
