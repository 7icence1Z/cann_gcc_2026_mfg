#!/bin/bash
# 多批-x（bx>1）+ 稠密/稀疏 的 fp16 与 fp32 对照：找「fp16 ∧ bx>1 把头部重复写一遍」的边界。
R=/workspace/dsh/wr/ab
cd $R || exit 1
export RADIUS_REF=$R/gen/radius_ref.py
while read -r nm m K n bx by dt r cell; do
  [ -z "$nm" ] && continue
  echo "--- gen $nm ---"
  python3 -B $R/gen/gen_c3.py $R/fx_$nm "$m" "$K" "$n" 2 "$bx" "$by" "$dt" "$r" "$cell"
done <<'EOF'
c3mb4fp16 200 64 16384 4 1 fp16 0.12 beyond-clamp-last
c3mb8fp16 200 64 16384 8 1 fp16 0.12 beyond-clamp-last
c3mb4fp32 200 64 16384 4 1 fp32 0.12 beyond-clamp-last
c3mb4f16sp 200 64 16384 4 1 fp16 0.02 beyond-clamp-last
c3mb2f16sp 200 64 16384 2 1 fp16 0.02 beyond-clamp-last
c3mb4f16dk 200 64 16384 4 1 fp16 2.0 beyond-clamp-last
EOF
echo "== mb gen DONE =="
for nm in c3mb4fp16 c3mb8fp16 c3mb4fp32 c3mb4f16sp c3mb2f16sp c3mb4f16dk; do
  echo "--- run $nm ---"
  bash $R/rep.sh v574 $nm v574 1 | grep -E '^(1 rc=|== md5|1 rc)'
  a=$(md5sum $R/rep_${nm}_v574/1.bin 2>/dev/null | cut -d' ' -f1)
  b=$(md5sum $R/fx_$nm/ref.bin 2>/dev/null | cut -d' ' -f1)
  if [ -z "$a" ] || [ -z "$b" ]; then echo "ERR $nm a=$a b=$b"
  elif [ "$a" = "$b" ]; then echo "OK  $nm"
  else echo "BAD $nm want=$b got=$a"; fi
done
echo "== mb DONE =="
