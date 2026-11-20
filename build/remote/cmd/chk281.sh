#!/bin/bash
# v281 探针图案逐槽核验：[m/2, 3m/4) 才写 i，其余 -2
set -u
OUT=/mnt/workspace/radius_ut/out
echo "=== 检查开始 ==="

check() {
  tag="$1"; K="$2"; M="$3"
  f="$OUT/$tag.out.txt"
  echo "== $tag (m=$M k=$K) =="
  if [ ! -f "$f" ]; then echo "  MISSING $f"; return; fi
  awk -v K="$K" -v m="$M" '
    /^CASE/ { next }
    NF >= 4 && $1 == "SLOT" {
      s=$2; r0=$3; r1=$4; i=int(s/K)
      inband = (i*2 >= m) && (i*4 < m*3)
      want = inband ? i : -2
      if (r0 != want) { b0++; if (b0<=4) printf "  BAD row0 slot=%d got=%d want=%d\n", s, r0, want }
      if (r1 != -2)  { b1++; if (b1<=4) printf "  BAD row1 slot=%d got=%d\n", s, r1 }
      if (r0 == -2) n2++
      if (r0 >= 0)  npos++
      if (inband) band++
      tot++
    }
    END {
      printf "  slots=%d row0(-2)=%d row0(>=0)=%d 中段查询槽数=%d\n", tot+0, n2+0, npos+0, band+0
      printf "  违规: row0=%d row1=%d\n", b0+0, b1+0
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
