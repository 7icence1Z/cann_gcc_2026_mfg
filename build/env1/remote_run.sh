#!/usr/bin/env bash
# radius 上机第一棒：真 ASC cmake 编译门禁 + 环境抓取 + 自动 dump aclnn 接口。
# 用法：bash remote_run.sh [ascend910b|ascend910_93]
# 产物：logs/（env + env_dump + 每个变体的 cmake/build 日志 + build.summary）、outputs/*.run、result.tar.gz
#
# CANNLab 坐标（实测，勿改成 /usr/local）：CANN 在 /home/developer/Ascend
#   镜像号：/home/developer/image-version.txt ；NPU 实例才有 npu-smi
#
# 判读只看一行：每个变体是否产出 custom_opp_*.run —— 那是"真编译成功"的硬证据
# （build_rc=0 但没有 .run 是伪成功，上届踩过）。
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
UNIT="${1:-ascend910b}"
mkdir -p "$ROOT/logs" "$ROOT/outputs"
SUM="$ROOT/logs/build.summary"; : > "$SUM"

# ---- 环境 ----
SENV=""
for se in /home/developer/Ascend/ascend-toolkit/set_env.sh \
          /usr/local/Ascend/ascend-toolkit/set_env.sh \
          "$HOME/Ascend/ascend-toolkit/set_env.sh"; do
  [ -f "$se" ] && { SENV="$se"; break; }
done
if [ -n "$SENV" ]; then . "$SENV" >/dev/null 2>&1 || true; fi
{
  echo "=== ENV ==="; date; uname -m; uname -r; nproc
  echo "set_env=${SENV:-<未找到>}"
  echo "ASCEND_HOME_PATH=${ASCEND_HOME_PATH:-<unset>}"
  cat /home/developer/image-version.txt 2>/dev/null | head -8
  command -v cmake >/dev/null && cmake --version | head -1
  command -v npu-smi >/dev/null && npu-smi info | head -20 || echo "npu-smi: 不可用（CPU 实例正常）"
  echo "UNIT_REQUESTED=$UNIT"
} > "$ROOT/logs/env.log" 2>&1

# ---- 环境体检（最前面跑，保证即使编译卡死也有环境记录）----
if [ -f "$ROOT/harness/env_dump.sh" ]; then
  timeout 600 bash "$ROOT/harness/env_dump.sh" >/dev/null 2>&1
  echo "[env_dump] rc=$?" | tee -a "$SUM"
fi

# ---- 逐变体真编译 ----
for d in "$ROOT"/code/*/; do
  v="$(basename "$d")"
  echo "[$v] start $(date +%H:%M:%S)" | tee -a "$SUM"
  cmake -S "$d" -B "$ROOT/build-$v" -DASCEND_COMPUTE_UNIT="$UNIT" > "$ROOT/logs/$v.cmake.log" 2>&1
  echo "[$v] cmake_rc=$?" | tee -a "$SUM"
  cmake --build "$ROOT/build-$v" -j"$(nproc)" > "$ROOT/logs/$v.build.log" 2>&1
  echo "[$v] build_rc=$?" | tee -a "$SUM"
  if ls "$ROOT/build-$v"/custom_opp_*.run >/dev/null 2>&1; then
    ls -l "$ROOT/build-$v"/custom_opp_*.run | tee -a "$SUM"
    cp -f "$ROOT/build-$v"/custom_opp_*.run "$ROOT/outputs/" 2>/dev/null || true
    echo "[$v] OK: custom_opp run package" | tee -a "$SUM"
  else
    echo "[$v] NO custom_opp run package" | tee -a "$SUM"
  fi
  # 自动生成的 aclnn 头（第二棒写 driver 要用它的真实签名，不猜）
  find "$ROOT/build-$v" -name 'aclnn_*.h' 2>/dev/null | head -5 | while read -r h; do
    echo "[$v] GEN_HEADER $h" | tee -a "$SUM"
    cp -f "$h" "$ROOT/outputs/$v.$(basename "$h")" 2>/dev/null || true
  done
  # 顺带把生成的 op 清单/接口文件也留一份（找 .run 里装了啥）
  find "$ROOT/build-$v" -maxdepth 2 -name 'op_host' -o -maxdepth 2 -name 'custom_*.json' 2>/dev/null | head -3 >> "$SUM" || true
  grep -n -m 40 -E "error:|fatal error|Error [0-9]+|undefined reference" \
    "$ROOT/logs/$v.build.log" >> "$SUM" 2>/dev/null || true
  echo "" >> "$SUM"
done

# ---- 可选 harness（跳过 env_dump，它已在最前面跑过）----
for h in "$ROOT"/harness/*.sh; do
  [ -f "$h" ] || continue
  n="$(basename "$h" .sh)"
  [ "$n" = "env_dump" ] && continue
  echo "[harness:$n] start $(date +%H:%M:%S)" | tee -a "$SUM"
  timeout 900 bash "$h" "$ROOT" > "$ROOT/logs/$n.log" 2>&1
  echo "[harness:$n] rc=$?" | tee -a "$SUM"
done

tar czf "$ROOT/result.tar.gz" -C "$ROOT" logs outputs 2>/dev/null || true
echo "REMOTE_DONE"
echo "--- 只需要把 result.tar.gz 下载回来 ---"
ls -l "$ROOT/result.tar.gz" 2>/dev/null || echo "result.tar.gz 未生成"
