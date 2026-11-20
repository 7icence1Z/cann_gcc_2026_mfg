#!/bin/bash
# v282 探针图案逐槽核验：只有 [3m/4, m) 写 i，其余 -2
set -u
OUT=/mnt/workspace/radius_ut/out
echo "=== 检查开始 ==="

check() {
  tag="$1"; K="$2"; M="$3"
  lo=$(( M * 3 / 4 )); hi=$M
  f="$OUT/$tag.out.txt"
  echo "== $tag (m=$M k=$K band=[$lo,$hi)) =="
  if [ ! -f "$f" ]; then echo "  MISSING $f"; return; fi
  awk -v K="$K" -v lo="$lo" -v hi="$hi" '
    /^CASE/ { next }
    NF >= 4 && $1 == "SLOT" {
      s=$2; r0=$3; r1=$4; i=int(s/K)
      inband = (i >= lo && i < hi)
      want = inband ? i : -2
      if (r0 != want) { b0++; if (b0<=3) printf "  BAD row0 slot=%d i=%d got=%d want=%d\n", s, i, r0, want }
      if (r1 != -2)  { b1++; if (b1<=3) printf "  BAD row1 slot=%d got=%d\n", s, r1 }
      if (r0 == -2) n2++
      if (r0 >= 0)  npos++
      if (inband) band++
      tot++
    }
    END {
      printf "  slots=%d row0(-2)=%d row0(>=0)=%d band_slots=%d\n", tot+0, n2+0, npos+0, band+0
      printf "  VIOL row0=%d row1=%d\n", b0+0, b1+0
    }' "$f"
  echo
}

check big_bn4    4 20
check k8_bn4     8 20
check m3x2_bn2   4 8
check sb1x1_bn4  4 8
check x1y2_bn2   4 8
check big_bn40   4 20
echo "=== 检查结束 ==="
