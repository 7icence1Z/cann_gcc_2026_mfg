#!/bin/bash
# v292 探针逐槽校验：o0 必须 == i + yb（yb 每个 y-批一个常数），o1 保持真实 j（∈ [-1,n) 或 -2 哨兵）。
# 不写死标签名与 py：直接扫 out/*.out.txt，按 CASE 的 bx/by/m/k 判断走探针还是真实路径，
# 并把 "row0 - int(s/k)" 的直方图打出来 —— 若 yb = py[b]，直方图必然只有 by 个不同的 delta，且每个块内一致。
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
      N = v["n"] + 0; bxv = v["bx"] + 0; byv = v["by"] + 0
      probe = !(bxv <= 1 && byv <= 1 && M * K == 2400)
      tot++
      if (probe) {
        nprobe++
        blk = int(s / K)
        d = r0 - blk
        if (blk in bd) { if (bd[blk] != d) bspan++ } else { bd[blk] = d; nblk++ }
        nd[d]++
        if (d < 0) bneg++
        if (r1 == -2) b2++
        else if (r1 < -1 || r1 >= N) brow1++
        else ndeal++
      } else {
        nreal++
      }
    }
    END {
      printf "  slots=%d probe=%d real=%d  blocks=%d  VIOL 块内delta不一致=%d r0<0=%d row1越界=%d row1=-2=%d row1真实=%d\n", \
             tot + 0, nprobe + 0, nreal + 0, nblk + 0, bspan + 0, bneg + 0, brow1 + 0, b2 + 0, ndeal + 0
      if (nprobe + 0 > 0) {
        line = "  delta 直方图:"
        for (d in nd) line = line sprintf(" [%d]x%d", d, nd[d])
        print line
      }
    }' "$f"
done
echo "=== 检查结束 ==="
