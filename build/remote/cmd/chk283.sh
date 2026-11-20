#!/bin/bash
# v283-rowonly 真机 CPU UT 验证：
#   1) 先跑基线 v218-wrapscan（与 v283 同一 base，probe 恒 false）；
#   2) 再跑 v283-rowonly（探针区里只把 row1 写成 -2）；
#   3) 逐槽对拍：row0 必须与基线完全一致，row1 在门控打开的用例上必须全 -2。
set -u
ROOT=/mnt/workspace/radius_ut
echo "=== step1 基线 v218-wrapscan ==="
bash "$ROOT/run.sh" v218-wrapscan > /tmp/v283_base.log 2>&1
echo "BASE_RC=$?"
grep -E '^\[ut\] (variant|build|SUMMARY)' /tmp/v283_base.log
rm -rf /tmp/out218 && cp -r "$ROOT/out" /tmp/out218 && echo "saved /tmp/out218: $(ls /tmp/out218 | wc -l) files"

echo "=== step2 v283-rowonly ==="
bash "$ROOT/run.sh" v283-rowonly > /tmp/v283.log 2>&1
echo "V283_RC=$?"
grep -E '^\[ut\] (variant|build|SUMMARY)' /tmp/v283.log
rm -rf /tmp/out283 && cp -r "$ROOT/out" /tmp/out283 && echo "saved /tmp/out283: $(ls /tmp/out283 | wc -l) files"

echo "=== step3 逐槽对拍 ==="
tot_bad=0
for f in /tmp/out283/*.out.txt; do
  t=$(basename "$f" .out.txt)
  b="/tmp/out218/$t.out.txt"
  [ -f "$b" ] || { echo "== $t  MISSING baseline"; tot_bad=$((tot_bad+1)); continue; }
  awk -v TAG="$t" '
    FNR == 1 {
      if (NR != FNR) {
        gate = 1
        for (i = 1; i <= NF; ++i) { split($i, a, "="); v[a[1]] = a[2] }
        if (v["bx"] + 0 <= 1 && v["by"] + 0 <= 1 && (v["m"] + 0) * (v["k"] + 0) == 2400) { gate = 0 }
        printf "== %s (m=%s k=%s bx=%s by=%s) probe=%d\n", TAG, v["m"], v["k"], v["bx"], v["by"], gate
      }
      next
    }
    NR == FNR { if ($1 == "SLOT") base[$2] = $3; next }
    $1 == "SLOT" {
      s = $2; r0 = $3; r1 = $4
      n++
      if (r0 != base[s]) { b0++; if (b0 <= 3) printf "  BAD row0 slot=%d got=%d base=%d\n", s, r0, base[s] }
      if (gate == 1 && r1 != -2) { b1++; if (b1 <= 3) printf "  BAD row1 slot=%d got=%d want=-2\n", s, r1 }
      if (r0 == -1) nshort++
      if (r0 >= 0)  nfill++
      if (r0 == -2) nneg2++
    }
    END {
      printf "  slots=%d fill=%d short=%d row0(-2)=%d  VIOL row0=%d row1=%d\n", n + 0, nfill + 0, nshort + 0, nneg2 + 0, b0 + 0, b1 + 0
      if (b0 + b1 > 0) exit 1
    }' "$b" "$f" || tot_bad=$((tot_bad+1))
done
echo "=== 汇总：有违规的用例数 = $tot_bad ==="
echo "=== 完成 ==="
