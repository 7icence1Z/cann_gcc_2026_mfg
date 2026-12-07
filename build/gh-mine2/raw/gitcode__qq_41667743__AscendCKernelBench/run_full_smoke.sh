#!/usr/bin/env bash
# AscendCKernelBench 全仓端到端 smoke 测试 — PR 前 / 重大改动后回归用。
#
# 设计目标:仓里每个顶层 .py 入口和每个 .sh 脚本都被实际跑一次(不只是 --help),
# 但每个 phase 只用 2~3 个算子,整体限制在 30~50 min / ~$2-3 Claude 成本。
# 任一 phase 失败不中断后续 phase,末尾汇总 PASS / FAIL / SKIP 表。
#
# 用法:
#   bash run_full_smoke.sh                # 完整跑(~30-50 min,需 Claude API + NPU 可用)
#   DRY_RUN=1   bash run_full_smoke.sh    # 跳过 phase 3-5/10,只静态检查 + --help(分钟级)
#   SKIP_WIKI=1 bash run_full_smoke.sh    # 没起 cann-wiki MCP server 时跳 phase 5
#   SKIP_NPU=1  bash run_full_smoke.sh    # 没 NPU 时跳 phase 6-8/11(只验生成路径 + 静态)
#
# 退出码 = FAIL 计数(0 = 全过)。
#
# 沙箱声明:Claude SDK 在 root + --dangerously-skip-permissions 组合下需要这个。
export IS_SANDBOX=1

set -u   # 不开 -e:某 phase 失败要继续跑后面

cd "$(dirname "$0")"

DRY_RUN="${DRY_RUN:-0}"
SKIP_WIKI="${SKIP_WIKI:-0}"
SKIP_NPU="${SKIP_NPU:-0}"

PASS=0; FAIL=0; SKIP=0
RESULTS=()

run_phase() {
    local name="$1"; shift
    echo
    echo "==== [PHASE] $name ===="
    "$@"
    local rc=$?
    if [ $rc -eq 0 ]; then
        echo "[PASS] $name"
        RESULTS+=("PASS  $name"); PASS=$((PASS+1))
    elif [ $rc -eq 77 ]; then
        echo "[SKIP] $name"
        RESULTS+=("SKIP  $name"); SKIP=$((SKIP+1))
    else
        echo "[FAIL] $name (exit=$rc)"
        RESULTS+=("FAIL  $name (exit=$rc)"); FAIL=$((FAIL+1))
    fi
}

skip_phase() {
    local name="$1"; local reason="$2"
    echo
    echo "==== [PHASE] $name -- SKIP ($reason) ===="
    RESULTS+=("SKIP  $name ($reason)"); SKIP=$((SKIP+1))
}

# --------------------------------------------------------------------------
# Phase 1-2: 静态检查 + --help(无外部依赖,无 cost,先做)
# --------------------------------------------------------------------------

phase_syntax_bash() {
    local rc=0
    for f in run_*.sh run_batch.sh; do
        bash -n "$f" || rc=1
    done
    return $rc
}
run_phase "syntax-bash" phase_syntax_bash

phase_syntax_py() {
    # Skip files under output/ and build artifacts; only check tracked .py
    git ls-files '*.py' | xargs -n1 python3 -m py_compile
}
run_phase "syntax-py" phase_syntax_py

run_phase "help-gen-write"  python3 generate_and_write.py --help
run_phase "help-gen-cc"     python3 generate_with_cc_and_wiki.py --help
run_phase "help-eval"       python3 evaluation.py --help
run_phase "help-batch"      bash run_batch.sh -h
# generate_baseline_statistics.py 没有 argparse,跳过 --help;importability 已被
# phase syntax-py 覆盖(py_compile + git ls-files '*.py')。
# eval_single_runner.py 接位置参数,argparse 烟测对它无意义,同上。

# --------------------------------------------------------------------------
# Phase 3-5: 真跑 Claude(DRY_RUN=1 时跳过整段,留 cost 给 CI 不跑此段)
# --------------------------------------------------------------------------

if [ "$DRY_RUN" = "1" ]; then
    skip_phase "gen-sdk-2op"   "DRY_RUN=1"
    skip_phase "gen-cli-2op"   "DRY_RUN=1"
    skip_phase "gen-wiki-1op"  "DRY_RUN=1"
    skip_phase "batch-smoke"   "DRY_RUN=1"
else
    # Phase 3: SDK 路径(默认),2 op 并行,带内联评测
    # 注:必须用 dataset.py 里真实存在的 op(add 只是 few-shot 示例,不在 dataset 里)
    run_phase "gen-sdk-2op" python3 generate_with_cc_and_wiki.py \
        --method sdk --ops relu sigmoid --gen-workers 2 \
        --model-name smoke-sdk --runs 1 --timeout 600 --eval-timeout 180

    # Phase 4: CLI 路径(新增),2 op 并行,带内联评测
    run_phase "gen-cli-2op" python3 generate_with_cc_and_wiki.py \
        --method cli --ops tanh gelu --gen-workers 2 \
        --model-name smoke-cli --runs 1 --timeout 600 --eval-timeout 180

    # Phase 5: Wiki skill 模式(需要 cann-wiki MCP server),只生成不评测
    if [ "$SKIP_WIKI" = "1" ]; then
        skip_phase "gen-wiki-1op" "SKIP_WIKI=1"
    else
        run_phase "gen-wiki-1op" python3 generate_with_cc_and_wiki.py \
            --method sdk --with-wiki --wiki-mode skill --ops relu \
            --model-name smoke-wiki --no-evaluate --timeout 600
    fi

    # Phase 10: 批量脚本(用 BATCH_SIZE=2 + fuse 第一批,只生成不评测)
    run_phase "batch-smoke" env WORKERS=2 BATCH_SIZE=2 TIMEOUT=600 \
        bash run_batch.sh 1 wiki --no-eval
fi

# --------------------------------------------------------------------------
# Phase 6-8: 评测路径(需 NPU)
# --------------------------------------------------------------------------

if [ "$SKIP_NPU" = "1" ]; then
    skip_phase "eval-serial"    "SKIP_NPU=1"
    skip_phase "eval-parallel"  "SKIP_NPU=1"
    skip_phase "static-eval"    "SKIP_NPU=1"
elif [ "$DRY_RUN" = "1" ]; then
    # DRY_RUN 时 smoke-sdk 目录不存在,evaluation.py 会立刻失败 — 直接跳
    skip_phase "eval-serial"    "DRY_RUN=1 (no smoke-sdk artifacts)"
    skip_phase "eval-parallel"  "DRY_RUN=1 (no smoke-sdk artifacts)"
    run_phase  "static-eval"    bash run_cc_static.sh   # 仅探测 SOC + AddConfig,不依赖 smoke-sdk
else
    run_phase "eval-serial"   python3 evaluation.py \
        --model smoke-sdk --ops relu sigmoid --workers 1
    run_phase "eval-parallel" python3 evaluation.py \
        --model smoke-sdk --ops relu sigmoid --workers 2
    run_phase "static-eval"   bash run_cc_static.sh
fi

# --------------------------------------------------------------------------
# Phase 9: 一键对比脚本(只跑 baseline gen,跳过 wiki 和 eval,验证脚本走通)
# --------------------------------------------------------------------------

if [ "$DRY_RUN" = "1" ]; then
    skip_phase "claude-test" "DRY_RUN=1"
else
    # CATEGORIES=reduce: 5 ops 而不是 fuse 的 100,把 phase 9 控在 ~7 min
    run_phase "claude-test" env SKIP_BASE=0 SKIP_WIKI=1 SKIP_EVAL=1 \
        CATEGORIES=reduce RUNS=1 TIMEOUT=600 \
        bash run_claude_code_test.sh
fi

# --------------------------------------------------------------------------
# Phase 12-13: 反作弊 + schema(无需 NPU,纯 Python)
# 注:generate_baseline_statistics.py 是 ~300 op 全量基线标定任务(最坏 10h),
# 不是 smoke 合适的入口,这里不跑;其 importability 已被 syntax-py 覆盖。
# --------------------------------------------------------------------------

# check_hack 需要一个提交目录;DRY_RUN 时用 reference/ 下任意算子的 stub 也行,
# 但更直接的:有 smoke-sdk 产物就用,否则跳。
SMOKE_OUT_DIR="output/ascendc/add_shot/0.0-1.0/smoke-sdk/run0"
if [ -d "$SMOKE_OUT_DIR" ] && ls "$SMOKE_OUT_DIR"/*.txt >/dev/null 2>&1; then
    run_phase "check-hack" python3 tools/check_hack.py "$SMOKE_OUT_DIR"
else
    skip_phase "check-hack" "no smoke-sdk artifacts to scan"
fi

# schema 校验在 smoke 子集上跑(快,~10 op),覆盖入口即可
run_phase "schema-validate" python3 tools/batch_validate_schema.py selected_ops_smoke.yaml

# --------------------------------------------------------------------------
# Phase 14: 清理 smoke 产物(失败也不影响总结果)
# --------------------------------------------------------------------------

echo
echo "==== [PHASE] cleanup ===="
rm -rf output/ascendc/add_shot/0.0-1.0/smoke-sdk
rm -rf output/ascendc/add_shot/0.0-1.0/smoke-cli
rm -rf output/ascendc/add_shot/0.0-1.0/smoke-wiki
rm -rf output/ascendc/add_shot/0.0-1.0/claude-code-fuse-1-wiki   # phase 10 产物
rm -rf output/ascendc/add_shot/0.0-1.0/claude-code               # phase 9 产物
echo "[INFO] smoke output dirs cleaned"

# --------------------------------------------------------------------------
# 汇总
# --------------------------------------------------------------------------

echo
echo "================ SUMMARY ================"
for line in "${RESULTS[@]}"; do
    echo "  $line"
done
echo "  ---------------"
echo "  Total: PASS=$PASS  FAIL=$FAIL  SKIP=$SKIP"
echo "========================================="

exit $FAIL
