#!/bin/bash
# v291 探针逐槽校验：row0 必须 == i（i = int(s/k)），row1 必须 == -1（全槽）。
# 门控 probe = !(bx<=1 && by<=1 && m*k==2400)：只有 bx==by==1 且 m*k==2400 的标签走真实路径，其余走探针。
# 脚本不写死标签名，直接扫 out/*.out.txt，并按 CASE 行里的 bx/by/m/k 自己判断该标签走哪条路。
set -u
OUT=/mnt/workspace/radius_ut/out
echo "=== 检查开始 ==="
for f in "$OUT"/*.out.txt; do
  tag=$(basename "$f" .out.txt)
  printf "== %s ==\n" "$tag"
  awk '
    /^CASE/ { for (q = 1; q <= NF; q++) { split($q, a, "="); v[a[1]] = a[2] } ; next }
    $1 == "SLOT" {
      s = $2; r0 = $3; r1 = $4; K = v["k"] + 0; M = v["m"] + 0
      bxv = v["bx"] + 0; byv = v["by"] + 0
      probe = !(bxv <= 1 && byv <= 1 && M * K == 2400)
      exp0 = int(s / K)
      if (probe) {
        nprobe++
        if (r0 != exp0) { b0++; if (b0 <= 3) printf "  BAD probe row0 slot=%d got=%d exp=%d\n", s, r0, exp0 }
        if (r1 != -1)   { b1++; if (b1 <= 3) printf "  BAD probe row1 slot=%d got=%d exp=-1\n", s, r1 }
      } else {
        nreal++
        if (r1 == -1) nempty++
        else nfill++
      }
      tot++
    }
    END {
      printf "  slots=%d probe_slots=%d  VIOL row0=%d row1=%d", tot + 0, nprobe + 0, b0 + 0, b1 + 0
      if (nreal + 0 > 0) printf "  [real] slots=%d empty=%d fill=%d", nreal + 0, nempty + 0, nfill + 0
      printf "\n"
    }' "$f"
done
echo "=== 检查结束 ==="
