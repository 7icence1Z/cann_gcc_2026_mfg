#!/usr/bin/env bash
# Run two Claude Code generation tests on AscendC fuse operators:
#   1. baseline (no extra context)
#   2. with AscendC Kernel Wiki retrieval via the cann-ask skill (default --wiki-mode skill)
# All runs are evaluated via evaluation.py for compile/correctness rate.
#
# Env overrides:
#   CATEGORIES   space-separated category list (default: fuse)
#   STRATEGY     prompt strategy            (default: add_shot)
#   RUNS         repeat count               (default: 1)
#   TIMEOUT      per-op claude timeout (s)  (default: 600)
#   SKIP_BASE    set to 1 to skip baseline
#   SKIP_WIKI    set to 1 to skip wiki-retrieval run
#   SKIP_EVAL    set to 1 to skip evaluation.py invocations

set -euo pipefail

CATEGORIES="${CATEGORIES:-fuse}"
STRATEGY="${STRATEGY:-add_shot}"
RUNS="${RUNS:-1}"
TIMEOUT="${TIMEOUT:-600}"
SKIP_BASE="${SKIP_BASE:-0}"
SKIP_WIKI="${SKIP_WIKI:-0}"
SKIP_EVAL="${SKIP_EVAL:-0}"

cd "$(dirname "$0")"

run_eval() {
    local model_name="$1"
    if [[ "$SKIP_EVAL" == "1" ]]; then
        echo "[SKIP] evaluation.py for $model_name"
        return
    fi
    echo "==> Evaluating $model_name"
    python evaluation.py \
        --model "$model_name" \
        --strategy "$STRATEGY" \
        --categories $CATEGORIES \
        --runs "$RUNS"
}

if [[ "$SKIP_BASE" != "1" ]]; then
    echo "==> [Test 1] Baseline (no best-practices)"
    python generate_with_cc_and_wiki.py \
        --model-name claude-code \
        --strategy "$STRATEGY" \
        --categories $CATEGORIES \
        --runs "$RUNS" \
        --timeout "$TIMEOUT" \
        --disable-skills \
        --no-evaluate
    run_eval claude-code
else
    echo "[SKIP] baseline test"
fi

if [[ "$SKIP_WIKI" != "1" ]]; then
    echo "==> [Test 2] With AscendC Kernel Wiki retrieval"
    python generate_with_cc_and_wiki.py \
        --model-name claude-code-wiki \
        --strategy "$STRATEGY" \
        --categories $CATEGORIES \
        --runs "$RUNS" \
        --timeout "$TIMEOUT" \
        --disable-skills \
        --with-wiki \
        --no-evaluate
    run_eval claude-code-wiki
else
    echo "[SKIP] wiki test"
fi

echo "==> Done."
