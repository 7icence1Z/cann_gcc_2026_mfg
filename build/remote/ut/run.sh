#!/bin/bash
# 在 CPU 实例上编译并运行 radius CPU UT 矩阵（tikicpulib / ICPU_RUN_KF）。
#   用法: bash run.sh [variant]         variant 默认 v218-wrapscan
# 产物: out/<tag>.out.txt（逐槽 row0/row1）、out/<tag>.in.txt（输入，可喂 tools/radius_ref.py）
set -u
VARIANT="${1:-v218-wrapscan}"
ROOT=/mnt/workspace/radius_ut
SRC=/mnt/workspace/radius_env1/code/"$VARIANT"
source /home/developer/Ascend/ascend-toolkit/set_env.sh >/dev/null 2>&1

cd "$ROOT" || { echo "[ut] no root $ROOT"; exit 1; }
rm -rf out build
mkdir -p out build

cp "$SRC/op_kernel/radius.cpp" radius_cur.cpp || { echo "[ut] no kernel at $SRC"; exit 1; }
cp "$SRC/op_kernel/radius_tiling.h" radius_tiling.h || { echo "[ut] no tiling.h"; exit 1; }
echo "[ut] variant=$VARIANT kernel_md5=$(md5sum radius_cur.cpp | cut -c1-16) bytes=$(wc -c < radius_cur.cpp)"

cmake -S . -B build -DCMAKE_BUILD_TYPE=Release > build/cmake.log 2>&1
if [ $? -ne 0 ]; then echo "[ut] CMAKE_FAIL"; tail -30 build/cmake.log; exit 1; fi
cmake --build build -j16 > build/make.log 2>&1
if [ $? -ne 0 ]; then
  echo "[ut] BUILD_FAIL"
  grep -nE "error:|Error " build/make.log | head -40
  echo "--- tail ---"
  tail -25 build/make.log
  exit 1
fi
echo "[ut] build OK"

nrun=0
nfail=0
while read -r tag bn bx by n m d k r seed ign; do
  [ -z "${tag:-}" ] && continue
  case "$tag" in \#*) continue ;; esac
  if ./build/ut "$tag" "$bn" "$bx" "$by" "$n" "$m" "$d" "$k" "$r" "$seed" "${ign:-0}"; then
    nrun=$((nrun + 1))
  else
    nfail=$((nfail + 1))
    echo "[ut] RUN_FAIL $tag"
  fi
done < cases.txt
echo "[ut] SUMMARY run=$nrun fail=$nfail"
ls out | wc -l
echo "[ut] ALL DONE"
