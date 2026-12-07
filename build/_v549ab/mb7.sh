#!/bin/bash
# c3 同形的两个**未被真机覆盖的轴**：D=3（普查说 D=2，但普查是模型）与 K=128（普查只说 K>=64）。
R=/workspace/dsh/wr/ab
cd $R || exit 1
export RADIUS_REF=$R/gen/radius_ref.py
while read -r nm m K n D dt r; do
  [ -z "$nm" ] && continue
  echo "--- gen $nm ---"
  python3 -B $R/gen/gen_c3.py $R/fx_$nm "$m" "$K" "$n" "$D" 1 1 "$dt" "$r" beyond-clamp-last
done <<'EOF'
c3D3_12 950 64 16384 3 fp16 0.12
c3D3f32 950 64 16384 3 fp32 0.12
c3K128 950 128 16384 2 fp16 0.12
c3K128f32 950 128 16384 2 fp32 0.12
EOF
echo "== mb7 gen DONE =="
for nm in c3D3_12 c3D3f32 c3K128 c3K128f32; do
  echo "--- run $nm ---"
  bash $R/rep.sh v574 $nm v574 1 | grep -E '^1 rc='
done
echo "== mb7 DONE =="
