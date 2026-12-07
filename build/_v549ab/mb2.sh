#!/bin/bash
# 判定 fp16∧bx>1 那个「头部写两遍」到底由什么决定：dtype / 密度 / K / n / bx。
R=/workspace/dsh/wr/ab
cd $R || exit 1
export RADIUS_REF=$R/gen/radius_ref.py
while read -r nm m K n bx by dt r; do
  [ -z "$nm" ] && continue
  echo "--- gen $nm ---"
  python3 -B $R/gen/gen_c3.py $R/fx_$nm "$m" "$K" "$n" 2 "$bx" "$by" "$dt" "$r" beyond-clamp-last
done <<'EOF'
c3mb4f32sp 200 64 16384 4 1 fp32 0.02
c3mb2f32sp 200 64 16384 2 1 fp32 0.02
c3mb4f16md 200 64 16384 4 1 fp16 0.06
c3mb4f16k16 200 16 16384 4 1 fp16 0.02
c3mb4f16n4k 200 64 4096 4 1 fp16 0.02
c3mb10f16sp 200 64 16384 10 1 fp16 0.02
EOF
echo "== mb2 gen DONE =="
for nm in c3mb4f32sp c3mb2f32sp c3mb4f16md c3mb4f16k16 c3mb4f16n4k c3mb10f16sp; do
  echo "--- run $nm ---"
  bash $R/rep.sh v574 $nm v574 1 | grep -E '^1 rc='
done
echo "== mb2 DONE =="
