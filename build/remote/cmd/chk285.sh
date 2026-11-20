#!/bin/bash
# v285 探针图案逐槽核验：row0 == i − py[b]（b = 查询 i 所属的 y 批：最大的 b 使 py[b] <= i）、row1 == -2
set -u
OUT=/mnt/workspace/radius_ut/out
echo "=== 检查开始 ==="
for tag in big_bn4 k8_bn4 m3x2_bn2 sb1x1_bn4 x1y2_bn2 big_bn40; do
  fo="$OUT/$tag.out.txt"
  fi="$OUT/$tag.in.txt"
  echo "== $tag =="
  if [ ! -f "$fo" ]; then echo "  MISSING $fo"; continue; fi
  if [ ! -f "$fi" ]; then echo "  MISSING $fi"; continue; fi
  awk '
    FNR == NR {
      if ($1 == "PY") { np = 0; for (q = 2; q <= NF; q++) { py[np] = $q + 0; np++ } }
      next
    }
    /^CASE/ { for (q = 1; q <= NF; q++) { split($q, a, "="); v[a[1]] = a[2] } ; next }
    $1 == "SLOT" {
      s = $2; r0 = $3; r1 = $4; K = v["k"] + 0; i = int(s / K)
      b = 0
      for (q = 0; q < np; q++) { if (py[q] <= i) b = q }
      want = i - py[b]
      if (r0 != want) { b0++; if (b0 <= 3) printf "  BAD row0 slot=%d i=%d b=%d py=%d want=%d got=%d\n", s, i, b, py[b], want, r0 }
      if (r1 != -2)   { b1++; if (b1 <= 3) printf "  BAD row1 slot=%d got=%d\n", s, r1 }
      if (r0 == want) nok++
      if (b > 0) nb1++
      tot++
    }
    END {
      printf "  k=%d np=%d slots=%d row0==local:%d  VIOL row0=%d row1=%d  slots_in_b>0:%d\n", v["k"] + 0, np + 0, tot + 0, nok + 0, b0 + 0, b1 + 0, nb1 + 0
    }' "$fi" "$fo"
  echo
done
echo "=== 检查结束 ==="
