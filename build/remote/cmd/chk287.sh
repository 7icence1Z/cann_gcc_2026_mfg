#!/bin/bash
# v287 探针图案逐槽核验：row0 恒 -2；row1 必须是 -1（空槽）或合法 j ∈ [0,n)
set -u
OUT=/mnt/workspace/radius_ut/out
echo "=== 检查开始 ==="
for tag in big_bn4 k8_bn4 m3x2_bn2 sb1x1_bn4 x1y2_bn2 big_bn40; do
  f="$OUT/$tag.out.txt"
  echo "== $tag =="
  if [ ! -f "$f" ]; then echo "  MISSING $f"; continue; fi
  awk '
    /^CASE/ { for (q = 1; q <= NF; q++) { split($q, a, "="); v[a[1]] = a[2] } ; next }
    $1 == "SLOT" {
      s = $2; r0 = $3; r1 = $4; N = v["n"] + 0
      if (r0 != -2) { b0++; if (b0 <= 3) printf "  BAD row0 slot=%d got=%d\n", s, r0 }
      if (r1 == -1)  { nempty++ }
      else if (r1 < 0 || r1 >= N) { b1++; if (b1 <= 3) printf "  BAD row1 slot=%d got=%d n=%d\n", s, r1, N }
      else { nfill++ }
      tot++
    }
    END { printf "  n=%d slots=%d row1_filled=%d row1_empty=%d  VIOL row0=%d row1=%d\n", v["n"] + 0, tot + 0, nfill + 0, nempty + 0, b0 + 0, b1 + 0 }' "$f"
  echo
done
echo "=== 检查结束 ==="
