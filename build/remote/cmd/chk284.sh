#!/bin/bash
# v284 探针图案逐槽核验：每个槽 row0 = i、row1 = -2
set -u
OUT=/mnt/workspace/radius_ut/out
echo "=== 检查开始 ==="
for tag in big_bn4 k8_bn4 m3x2_bn2 sb1x1_bn4 x1y2_bn2 big_bn40; do
  f="$OUT/$tag.out.txt"
  echo "== $tag =="
  if [ ! -f "$f" ]; then echo "  MISSING $f"; continue; fi
  awk -v TAG="$tag" '
    /^CASE/ { for (i=1;i<=NF;i++) { split($i,a,"="); v[a[1]]=a[2] } ; next }
    $1 == "SLOT" {
      s=$2; r0=$3; r1=$4; K=v["k"]+0; i=int(s/K)
      if (r0 != i)   { b0++; if (b0<=3) printf "  BAD row0 slot=%d i=%d got=%d\n", s, i, r0 }
      if (r1 != -2)  { b1++; if (b1<=3) printf "  BAD row1 slot=%d got=%d\n", s, r1 }
      if (r0 == i)   nok++
      tot++
    }
    END {
      printf "  k=%d slots=%d row0==i:%d  VIOL row0=%d row1=%d\n", v["k"]+0, tot+0, nok+0, b0+0, b1+0
    }' "$f"
  echo
done
echo "=== 检查结束 ==="
