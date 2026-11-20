#!/usr/bin/env bash
# 00_env.sh —— NPU 实例上「第一分钟」诊断 + AscendC 原语签名提取（只读）
# 用法：bash build/npu/00_env.sh
# 产出：屏幕上分段打印 + 全量落到 build/npu/sigs.txt
set -u
OUT="build/npu/sigs.txt"
mkdir -p build/npu
: > "$OUT"
log() { echo "$@" | tee -a "$OUT"; }

echo "================ 1. 环境 ================" | tee -a "$OUT"
for v in ASCEND_HOME_PATH ASCEND_HOME ASCEND_TOOLKIT_HOME CANN_HOME ASCEND_OPP_PATH; do
  eval "val=\${$v:-<unset>}"; log "  $v = $val"
done
log "  uname: $(uname -a)"
log "  cpu/gpu: $(nproc) cores"
if command -v npu-smi >/dev/null 2>&1; then
  log "  --- npu-smi info ---"
  timeout 20 npu-smi info 2>&1 | head -30 | tee -a "$OUT"
else
  log "  npu-smi: NOT FOUND"
fi
if [ -x "$ASCEND_HOME_PATH/tools/ascend_install.info" ] 2>/dev/null; then :; fi
for f in "$ASCEND_HOME_PATH/version.cfg" "$ASCEND_HOME_PATH/version.info" "$ASCEND_HOME_PATH/compiler/version.info"; do
  [ -f "$f" ] && { log "  --- $f ---"; head -8 "$f" | tee -a "$OUT"; }
done

echo | tee -a "$OUT"
echo "================ 2. 关键头文件定位 ================" | tee -a "$OUT"
KOP=$(timeout 60 find "$ASCEND_HOME_PATH" -name kernel_operator.h 2>/dev/null | head -3)
log "  kernel_operator.h:"; echo "$KOP" | sed 's/^/    /' | tee -a "$OUT"
TIK=$(timeout 60 find "$ASCEND_HOME_PATH" -maxdepth 6 -type d -name tikcfw 2>/dev/null | head -3)
log "  tikcfw dirs:";  echo "$TIK" | sed 's/^/    /' | tee -a "$OUT"
TKL=$(timeout 60 find "$ASCEND_HOME_PATH" -name 'tikicpulib*' 2>/dev/null | head -5)
log "  tikicpulib:";   echo "$TKL" | sed 's/^/    /' | tee -a "$OUT"
CCEC=$(command -v ccec || true); log "  ccec = ${CCEC:-<not in PATH>}"
log "  git rev-parse (repo): $(git rev-parse --short HEAD 2>/dev/null || echo '<not a git repo>')"
log "  ls ops/radius | tail -3:"; ls ops/radius 2>/dev/null | tail -3 | sed 's/^/    /' | tee -a "$OUT"

echo | tee -a "$OUT"
echo "================ 3. 原语逐字签名（真头文件） ================" | tee -a "$OUT"
# 只看工具链 include 区，避免全盘扫
SEARCH_DIRS=""
for d in "$ASCEND_HOME_PATH/include" "$ASCEND_HOME_PATH/compiler/tikcpp" "$ASCEND_HOME_PATH/compiler/tikcpp/tikcfw"; do
  [ -d "$d" ] && SEARCH_DIRS="$SEARCH_DIRS $d"
done
if [ -z "$SEARCH_DIRS" ] && [ -n "$KOP" ]; then
  SEARCH_DIRS=$(dirname "$(echo "$KOP" | head -1)")
fi
log "  search dirs:$SEARCH_DIRS"
PRIMS="CreateVecIndex ArithProgression CumSum WholeReduceSum BlockReduceSum ReduceSum WholeReduceMin WholeReduceMax ReduceMin ReduceMax Select GatherMask Sort32 CompareScalar Scatter"
for p in $PRIMS; do
  log ""
  log "  ---------- $p ----------"
  # 1) 头文件里的声明/定义（含模板）, 去掉注释行
  timeout 60 grep -rn --include='*.h' --include='*.hpp' -E "(void|__aicore__|template).*[^A-Za-z_]$p[[:space:]]*\(" $SEARCH_DIRS 2>/dev/null \
    | grep -v '^\s*//' | head -6 | sed 's/^/    H| /' | tee -a "$OUT"
  # 2) 兜底：接口实现 .cpp（有些 API 只有实现没声明）
  timeout 60 grep -rn --include='*.cpp' -E "[^A-Za-z_]$p[[:space:]]*\(" $SEARCH_DIRS 2>/dev/null \
    | head -3 | sed 's/^/    C| /' | tee -a "$OUT"
done

echo | tee -a "$OUT"
echo "================ 4. 重点确认（这四条决定下一发） ================" | tee -a "$OUT"
for p in CreateVecIndex ArithProgression CumSum; do
  hit=$(grep -c "    H| .*$p" "$OUT" 2>/dev/null || echo 0)
  log "  $p : $hit 条头文件命中"
done
echo | tee -a "$OUT"
echo "全部输出已写入 $OUT" | tee -a "$OUT"
