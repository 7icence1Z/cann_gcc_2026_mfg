#!/bin/bash
# gen2.sh —— 第二轮真机网格（远端生成，零二进制上传）
#   ① 坐标量级 S（半精度溢出探针）  ② 超大 n  ③ bx≠by 多批（本地 519 条从未覆盖的洞）  ④ 大 m
set +e
R=/workspace/dsh/wr/ab
G=$R/gen
export RADIUS_REF=$G/radius_ref.py
PY="python3 -B $G/gen_c3.py"

echo "## ① 坐标量级（m=200 K=64 n=4096 D=2 fp16，r=0.12·S；若某臂把 d2 算在 fp16 里，S≥100 就会 inf）"
for S in 1 10 100 1000 10000; do
  r=$(python3 -c "print(0.12*$S)")
  $PY $R/fx_c3s$S 200 64 4096 2 1 1 fp16 $r | tail -1
done
echo "## ①b fp32 对照（S=100 / 10000，d2 在 fp32 里不会溢出 ⇒ 必须全绿）"
for S in 100 10000; do
  r=$(python3 -c "print(0.12*$S)")
  $PY $R/fx_c3s${S}f32 200 64 4096 2 1 1 fp32 $r | tail -1
done

echo "## ② 超大 n（m=48 K=64 fp16 r=0.12）"
for n in 32768 65536 131071; do
  $PY $R/fx_c3Ln$n 48 64 $n 2 1 1 fp16 0.12 | tail -1
done

echo "## ③ bx≠by 多批（m=32 K=16 D=2 n=2048，r=0.2 稠密 / 0.02 稀疏）"
for dt in fp16 fp32; do
  for r in 0.2 0.02; do
    tag=$(echo $r | tr -d '.')
    $PY $R/fx_c3B21${dt}${tag} 32 16 2048 2 2 1 $dt $r | tail -1
    $PY $R/fx_c3B12${dt}${tag} 32 16 2048 2 1 2 $dt $r | tail -1
    $PY $R/fx_c3B22${dt}${tag} 32 16 2048 2 2 2 $dt $r | tail -1
    $PY $R/fx_c3B32${dt}${tag} 32 16 2048 2 3 2 $dt $r | tail -1
    $PY $R/fx_c3B23${dt}${tag} 32 16 2048 2 2 3 $dt $r | tail -1
  done
done

echo "## ④ 大 m"
$PY $R/fx_c3M2000 2000 64 4096 2 1 1 fp16 0.12 | tail -1

echo "== gen2 DONE: $(ls -d $R/fx_c3s* $R/fx_c3L* $R/fx_c3B* $R/fx_c3M2000 2>/dev/null | wc -l) 档 =="
