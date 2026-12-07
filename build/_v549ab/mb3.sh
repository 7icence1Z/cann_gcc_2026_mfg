#!/bin/bash
# c3 同形（m=950 K=64 n=16384 fp16 D=2 **单批**）的密度扫描：
# 判「未填满的查询」在**单批**下会不会也被「头部写两遍」咬到 —— 这是 c3 能不能吃到这条的分水岭。
R=/workspace/dsh/wr/ab
cd $R || exit 1
export RADIUS_REF=$R/gen/radius_ref.py
while read -r nm r; do
  [ -z "$nm" ] && continue
  echo "--- gen $nm (r=$r) ---"
  python3 -B $R/gen/gen_c3.py $R/fx_$nm 950 64 16384 2 1 1 fp16 "$r"
done <<'EOF'
c3d03 0.03
c3d05 0.05
c3d07 0.07
c3d09 0.09
c3d11 0.11
EOF
echo "== mb3 gen DONE =="
for nm in c3d03 c3d05 c3d07 c3d09 c3d11; do
  echo "--- run $nm ---"
  bash $R/rep.sh v574 $nm v574 1 | grep -E '^1 rc='
done
echo "== mb3 DONE =="
