#!/usr/bin/env bash
# remote_run_radius.sh —— 实例上「真编译整包 + 原语签名提取」（改编自 tools/legacy-eigh/templates/remote_run.sh）
# 用法：bash remote_run_radius.sh
# 产物：logs/env.log、logs/sigs.txt、logs/<pkg>.{cmake,build}.log、logs/build.summary、result.tar.gz
set -uo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$ROOT/logs" "$ROOT/outputs"
SUM="$ROOT/logs/build.summary"
: > "$SUM"
say() { echo "$@" | tee -a "$SUM"; }

# ---------- 0. 环境 ----------
for s in /home/developer/Ascend/ascend-toolkit/set_env.sh \
         /usr/local/Ascend/ascend-toolkit/set_env.sh \
         /usr/local/Ascend/ascend-toolkit/latest/set_env.sh; do
  if [ -f "$s" ]; then source "$s" && say "sourced: $s" && break; fi
done
{
  echo "=== ENV ==="; date; uname -m; uname -r; nproc
  cat /home/developer/image-version.txt 2>/dev/null
  echo "ASCEND_HOME_PATH=${ASCEND_HOME_PATH:-<unset>}"
  echo "ASCEND_OPP_PATH=${ASCEND_OPP_PATH:-<unset>}"
  command -v cmake && cmake --version | head -1
  command -v g++ && g++ --version | head -1
  command -v ccec || echo "ccec: not in PATH"
  command -v npu-smi && timeout 20 npu-smi info | head -25 || echo "npu-smi: not found"
  for f in "$ASCEND_HOME_PATH"/version.cfg "$ASCEND_HOME_PATH"/compiler/version.info; do
    [ -f "$f" ] && { echo "--- $f ---"; head -6 "$f"; }
  done
  echo "--- code tree ---"; find "$ROOT/code" -maxdepth 3 -type f | sort
} > "$ROOT/logs/env.log" 2>&1
say "env -> logs/env.log"

# ---------- 1. 原语逐字签名 ----------
SIG="$ROOT/logs/sigs.txt"; : > "$SIG"
if [ -n "${ASCEND_HOME_PATH:-}" ]; then
  KOP=$(timeout 60 find "$ASCEND_HOME_PATH" -name kernel_operator.h 2>/dev/null | head -1)
  echo "kernel_operator.h = ${KOP:-<none>}" | tee -a "$SIG"
  SD=""
  for d in "$ASCEND_HOME_PATH/include" "$ASCEND_HOME_PATH/compiler/tikcpp" "$ASCEND_HOME_PATH/compiler/tikcpp/tikcfw"; do
    [ -d "$d" ] && SD="$SD $d"
  done
  [ -z "$SD" ] && [ -n "$KOP" ] && SD=$(dirname "$KOP")
  echo "search=$SD" | tee -a "$SIG"
  for p in CreateVecIndex ArithProgression Cast CumSum WholeReduceSum BlockReduceSum ReduceSum Select GatherMask CompareScalar; do
    echo "" >> "$SIG"; echo "########## $p ##########" >> "$SIG"
    timeout 60 grep -rn --include='*.h' --include='*.hpp' -E "[^A-Za-z_]$p[[:space:]]*\(" $SD 2>/dev/null | head -12 >> "$SIG"
  done
fi
say "sigs -> logs/sigs.txt ($(wc -l < "$SIG") lines)"

# ---------- 2. 真编译门禁 ----------
for d in "$ROOT"/code/*/; do
  v="$(basename "$d")"
  say "[$v] start $(date +%H:%M:%S)"
  B="$ROOT/build-$v"
  cmake -S "$d" -B "$B" -DASCEND_COMPUTE_UNIT=ascend910b \
        -DCMAKE_PREFIX_PATH="${ASCEND_HOME_PATH:-}/compiler/tikcpp/ascendc_kernel_cmake" \
        > "$ROOT/logs/$v.cmake.log" 2>&1
  rc1=$?
  if [ $rc1 -ne 0 ]; then
    # 兜底：不带 PREFIX_PATH 再试一次
    cmake -S "$d" -B "$B" -DASCEND_COMPUTE_UNIT=ascend910b > "$ROOT/logs/$v.cmake2.log" 2>&1
    rc1=$?
    say "[$v] cmake_rc=$rc1 (fallback tried)"
  else
    say "[$v] cmake_rc=$rc1"
  fi
  cmake --build "$B" -j"$(nproc)" > "$ROOT/logs/$v.build.log" 2>&1
  say "[$v] build_rc=$?"
  if ls "$B"/custom_opp_*.run >/dev/null 2>&1; then
    ls -l "$B"/custom_opp_*.run | tee -a "$SUM"
    cp -f "$B"/custom_opp_*.run "$ROOT/outputs/" 2>/dev/null || true
    say "[$v] *** COMPILE OK ***"
  else
    say "[$v] no custom_opp run package"
  fi
  grep -n -m 40 -E "error:|fatal error|Error [0-9]+|No matching function" "$ROOT/logs/$v.build.log" 2>/dev/null >> "$SUM"
  echo "" >> "$SUM"
done

tar czf "$ROOT/result.tar.gz" -C "$ROOT" logs outputs 2>/dev/null || true
echo "REMOTE_DONE"
ls -l "$ROOT/result.tar.gz" 2>/dev/null || echo "result.tar.gz 未生成"
echo "======== SUMMARY ========"; cat "$SUM"
