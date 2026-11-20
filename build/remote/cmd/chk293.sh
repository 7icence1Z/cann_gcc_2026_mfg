#!/bin/bash
# v293 填充批布局逐槽校验（第 106 炮）
#   块 β 的 row0 必须是「反查出来的查询号」q = py[b] + (β - b*Qp)，Qp = m/by
#   ⇒ delta = r0 - β = py[b] - b*Qp 在**块内恒定**、且在同一条「批槽」内恒定（只在 β % Qp == 0 处换批）。
#   空块（golden 没写到的批间空档）两行都必须 (-1,-1)。
#   非 pad 的 tag（by == 1）必须仍是恒等布局 r0 == β —— 这是 v292 的回归项。
set -u
OUT=/mnt/workspace/radius_ut/out
echo "=== 检查开始 ==="
for f in "$OUT"/*.out.txt; do
  tag=$(basename "$f" .out.txt)
  printf "== %s ==\n" "$tag"
  awk '
    /^CASE/ { for (q = 1; q <= NF; q++) { split($q, a, "="); v[a[1]] = a[2] } ; next }
    $1 == "SLOT" {
      s = $2; r0 = $3; r1 = $4
      K = v["k"] + 0; M = v["m"] + 0; N = v["n"] + 0
      bxv = v["bx"] + 0; byv = v["by"] + 0
      probe = !(bxv <= 1 && byv <= 1 && M * K == 2400)
      pad = (probe && byv > 1 && M > 0)
      qp = (byv > 0) ? int(M / byv) : M
      tot++
      if (!pad) {
        nreal++
        if (r0 == -1 && r1 == -1) { nrealemp++ }
        else if (r0 == int(s / K)) { nrealid++ }
        else { nrealbad++; if (nrealbad <= 3) printf "  BAD-REAL s=%d r0=%d 期望 %d\n", s, r0, int(s / K) }
        next
      }
      npad++
      blk = int(s / K)
      b = (qp > 0) ? int(blk / qp) : 0
      if (r0 == -1) {
        nemp++
        if (r1 != -1) { badempty++ }
      } else {
        if (r0 < 0 || r0 >= M) { badrange++; next }
        if (r1 < -1 || r1 >= N) { badr1++ }
        d = r0 - blk
        if (blk in bd) {
          if (bd[blk] != d) { badinblk++; if (badinblk <= 3) printf "  BAD-INBLK blk=%d d=%d 前值 %d\n", blk, d, bd[blk] }
        } else { bd[blk] = d; nblk++ }
        if (b in bdd) {
          if (bdd[b] != d) { badinbat++; if (badinbat <= 3) printf "  BAD-INBAT b=%d d=%d 前值 %d\n", b, d, bdd[b] }
        } else { bdd[b] = d; nbat++ }
        if (!(d in nd)) { ndn++ }
        nd[d]++
      }
    }
    END {
      printf "  slots=%d pad=%d real=%d 非空块=%d 批槽数=%d 空槽=%d\n", tot + 0, npad + 0, nreal + 0, nblk + 0, nbat + 0, nemp + 0
      printf "  VIOL 块内delta不一致=%d 批内delta不一致=%d 空块row1非-1=%d r0越界=%d row1越界=%d\n", \
             badinblk + 0, badinbat + 0, badempty + 0, badrange + 0, badr1 + 0
      if (nreal + 0 > 0) {
        printf "  回归(非pad): 恒等=%d 全空=%d 错=%d\n", nrealid + 0, nrealemp + 0, nrealbad + 0
      }
      if (ndn + 0 > 0) {
        line = "  delta 直方图(qp=" qp "):"
        for (d in nd) line = line sprintf(" [%d]x%d", d, nd[d])
        print line
      }
    }' "$f"
done
echo "=== 检查结束 ==="
