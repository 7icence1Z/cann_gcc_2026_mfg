#!/bin/bash
# ============================================================================
# 满填档 g1 分解（一次性跑完，真机开了就只用这一条）
#   目的：在 **K 槽全填** 的夹具上重做 g1..g4 阶梯，回答两个问题：
#     ① g1（只剩 y 载入 + 空槽收尾 + 攒批 flush）在满填档还剩多少 —— 若仍 ~32 µs，
#        那 32 µs 全是入口/骨架，与槽位无关；若掉到 ~10 µs，说明 g1 里确实有槽位活。
#     ② 空槽收尾在满填档的理论上限 = 每核 ~54 槽 × 2 × 4.9 ns ≈ 0.53 µs
#        ⇒ 若 h1k 在同夹具上还能砍掉 >5 µs，就证明 h1k 的收益**不是空槽**（真机直接裁决）。
#   夹具：fx_full（m=950 K=64 n=16384 D=2 fp16，顶满率 100%）/ fx_half（50% 填）对照。
#   臂：bd592（基线）/ g1 g2 g3 g4（既有四刀）/ h1k（空槽向量铺底刀）
#   读法：每臂 3 进程 × reps=10 取 min；OUTBIN 只在 bd592 vs h1k 之间对拍（其余刀本来就不写全）
# ============================================================================
set +e
R=/workspace/dsh/wr/ab
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
export RADIUS_REF=$R/gen/radius_ref.py

# ---------- 0) 夹具（本地算好再推：远端不装 numpy 也能跑） ----------
echo "=== [0] fixtures ==="
ls -l $R/fx_full/meta.txt $R/fx_half/meta.txt 2>/dev/null || echo "MISSING: 先把 fx_full / fx_half 推上来"

bd () {  # $1=pk
  cp $R/vsrc/$1.cpp $R/proj_qq/op_kernel/radius.cpp
  bash $R/build_priv.sh $1 bg | grep -E 'build rc=|install rc=|BUILD DONE|error:'
  echo "  inst[$1]=$(cut -c1-16 $R/pinstall/$1/kernel_md5.txt 2>/dev/null)"
}

envs () {
  local I3=$R/pinstall/$1/vendors/custom
  export LD_LIBRARY_PATH=$I3/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
  export ASCEND_CUSTOM_OPP_PATH=$I3
  export RADIUS_RDIM=20
}

rx () {  # $1=pk $2=fx [procs]
  local p=${3:-3}
  envs $1
  for i in $(seq 1 $p); do
    export OUTBIN=$R/gf_${1}_${2}_p$i.bin
    line=$(timeout 200 $R/driver3 $R/fx_$2 10 2>&1 | grep -m1 '^TIMING')
    echo "  $1 $2 p$i $line md5=$(md5sum $OUTBIN 2>/dev/null | cut -c1-12)"
  done
}

echo "=== [1] build ==="
for pk in bd592 g1 g2 g3 g4 h1k; do
  echo "--- $pk"
  bd $pk
done

echo "=== [2] run on fx_full ==="
for pk in bd592 g1 g2 g3 g4 h1k; do rx $pk full; done

echo "=== [3] run on fx_half（50% 填对照）==="
for pk in bd592 g1 h1k; do rx $pk half; done

echo "=== [4] OUTBIN 对拍（只对语义上应逐字节相同的两臂）==="
md5sum $R/gf_bd592_full_p1.bin $R/gf_h1k_full_p1.bin 2>/dev/null
echo "=== FULL LADDER DONE ==="