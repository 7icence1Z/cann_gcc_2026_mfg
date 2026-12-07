#!/bin/bash
# 「边界密度」扫描：真多批 x（bx>1）+ 每查询**批内**命中数恰好跨在 K=64 两侧
#   ⇒ bhead 的 `B ++ C ++ B ++ A` 只在 |B|<K 的查询上暴露 ⇒ **同一二进制、按输入随机性时对时错**。
#   目的：看错误元素比例能否落到判题机那次 WA 的 15.8% 量级（不反推分母，只看比例）。
R=/workspace/dsh/wr/ab
cd $R || exit 1
export RADIUS_REF=$R/gen/radius_ref.py
while read -r nm bx r; do
  [ -z "$nm" ] && continue
  echo "--- gen $nm ---"
  python3 -B $R/gen/gen_c3.py $R/fx_$nm 950 64 16384 2 "$bx" 1 fp16 "$r" beyond-clamp-last
done <<'EOF'
c3k4_06 4 0.06
c3k4_07 4 0.07
c3k4_08 4 0.08
c3k2_04 2 0.04
c3k2_05 2 0.05
EOF
echo "== mb6 gen DONE =="
for nm in c3k4_06 c3k4_07 c3k4_08 c3k2_04 c3k2_05; do
  echo "--- run $nm ---"
  bash $R/rep.sh v574 $nm v574 1 | grep -E '^1 rc='
done
echo "== mb6 DONE =="
