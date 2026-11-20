#!/bin/bash
# v288 逐槽核验：真实输出 + 定位 b >= bx（被 seg 分支整段清零）的槽
set -u
OUT=/mnt/workspace/radius_ut/out
echo "=== 检查开始 ==="
for tag in big_bn4 k8_bn4 m3x2_bn2 sb1x1_bn4 x1y2_bn2 big_bn40; do
  fi="$OUT/$tag.in.txt"
  echo "== $tag =="
  if [ ! -f "$fi" ]; then echo "  MISSING $fi"; continue; fi
  awk -v IN="$fi" '
    BEGIN {
      while ((getline line < IN) > 0) {
        if (line ~ /^CASE/) {
          np = split(line, w, " ")
          for (q = 1; q <= np; q++) { split(w[q], a, "="); v[a[1]] = a[2] }
        } else if (line ~ /^PY /) {
          nb = split(line, w, " "); npy = 0
          for (q = 2; q <= nb; q++) py[npy++] = w[q] + 0
        }
      }
      close(IN)
      K = v["k"] + 0; BX = v["bx"] + 0; BY = v["by"] + 0; M = v["m"] + 0
    }
    $1 == "SLOT" {
      s = $2 + 0; r0 = $3 + 0; r1 = $4 + 0
      i = int(s / K)
      b = 0; for (q = 1; q < npy; q++) if (py[q] <= i) b = q
      if (b >= BX) { kill++; if (r0 == -1 && r1 == -1) killempty++ }
      if (r0 == -1 && r1 == -1) empty++
      else { fill++ }
      if (i >= M) over++
      tot++
    }
    END {
      printf "  k=%d bx=%d by=%d n=%d m=%d | slots=%d fill=%d empty=%d\n", K, BX, BY, v["n"] + 0, M, tot + 0, fill + 0, empty + 0
      printf "  b>=bx 槽=%d 其中全 (-1,-1)=%d | i>=m 槽=%d\n", kill + 0, killempty + 0, over + 0
    }' "$OUT/$tag.out.txt"
  echo
done
echo "=== 检查结束 ==="
