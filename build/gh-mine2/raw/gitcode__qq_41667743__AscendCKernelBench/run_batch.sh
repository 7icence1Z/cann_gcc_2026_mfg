#!/usr/bin/env bash
# Parametrized batch runner — replaces the 60 batch_NN_*.sh that lived here.
#
# Entry point: generate_with_cc_and_wiki.py (parallel generation + optional
# overlapped inline evaluation; default ON, pass --no-eval to skip).
#
# Usage:
#   run_batch.sh                            # default: selected_ops.yaml (40 ops), wiki, eval ON
#   run_batch.sh --smoke                    # selected_ops_smoke.yaml (10 ops), wiki, eval ON
#   run_batch.sh <scope> [<variant>] [--no-eval]
#     scope:   selected (default) | smoke | <N:1..> | all
#              flag aliases: --selected, --smoke
#              selected/smoke      -> read ops from selected_ops[_smoke].yaml
#              <N>                  -> fuse category, batch N of $BATCH_SIZE ops
#              all                  -> all fuse category ops
#     variant: baseline | wiki              (default: wiki)
#     --no-eval flag: skip inline evaluation (default: evaluate immediately)
#
# Env overrides:
#   STRATEGY     prompt strategy            (default add_shot)
#   RUNS         repeat count               (default 1)
#   TIMEOUT      per-op gen timeout (s)     (default 1800;--with-device 自动 bump)
#   EVAL_TIMEOUT per-op eval timeout (s)    (default 600;--no-eval 时无效)
#   WORKERS      --gen-workers              (default 4;--with-device 强制改 1)
#   BATCH_SIZE   fuse ops per batch         (default 10)
#   MODEL        override default model-name
set -euo pipefail

# Claude Code CLI 禁止 root + --dangerously-skip-permissions 组合,这里显式声明
# 沙箱环境以放行(SDK 内部用 permission_mode=bypassPermissions)。
export IS_SANDBOX=1

cd "$(dirname "$0")"

# ---- parse args: flags can appear anywhere, positionals are <scope> <variant> ----
# When --smoke/--selected flag is given, it sets scope and the only remaining
# positional is variant. Without a flag, positionals are [<scope> <variant>].
SCOPE="selected"
SCOPE_FROM_FLAG=0
NO_EVAL=0
POSITIONAL=()
for arg in "$@"; do
    case "$arg" in
        --smoke)    SCOPE="smoke";    SCOPE_FROM_FLAG=1 ;;
        --selected) SCOPE="selected"; SCOPE_FROM_FLAG=1 ;;
        --no-eval|--no-evaluate) NO_EVAL=1 ;;
        -h|--help)
            sed -n '2,25p' "$0"
            exit 0 ;;
        *) POSITIONAL+=("$arg") ;;
    esac
done
if [ "$SCOPE_FROM_FLAG" -eq 1 ]; then
    VARIANT="${POSITIONAL[0]:-wiki}"
else
    [ "${#POSITIONAL[@]}" -ge 1 ] && SCOPE="${POSITIONAL[0]}"
    VARIANT="${POSITIONAL[1]:-wiki}"
fi

STRATEGY="${STRATEGY:-add_shot}"
RUNS="${RUNS:-1}"
TIMEOUT="${TIMEOUT:-1800}"        # per-op 生成超时(秒,~30 min)
EVAL_TIMEOUT="${EVAL_TIMEOUT:-600}"  # per-op 评测超时(秒,~10 min)
WORKERS="${WORKERS:-4}"           # K 路并行生成(--with-device 下会被强制改 1)
BATCH_SIZE="${BATCH_SIZE:-10}"

# ---- variant -> wiki/disable flags + model-name tag ----
case "$VARIANT" in
    baseline)
        VTAG="-baseline"
        VFLAG=""
        # 纯 LLM 能力评测,关掉所有 slash-command/skill 工具
        DISABLE_FLAG="--disable-skills" ;;
    wiki)
        VTAG="-wiki"
        VFLAG="--with-wiki"
        # 保留 skills,让 cann-ask skill + cann-wiki MCP tools 都能被调用
        DISABLE_FLAG="" ;;
    *) echo "[run_batch.sh] unknown variant: $VARIANT (expect baseline|wiki)" >&2; exit 1 ;;
esac

# ---- eval on/off ----
if [ "$NO_EVAL" -eq 1 ]; then
    EFLAG="--no-evaluate"
    EVAL_STATUS="off"
else
    EFLAG="--eval-timeout $EVAL_TIMEOUT"
    EVAL_STATUS="on"
fi

# ---- resolve ops by scope ----
case "$SCOPE" in
    selected|smoke)
        if [ "$SCOPE" = "smoke" ]; then YAML="selected_ops_smoke.yaml"
        else YAML="selected_ops.yaml"; fi
        [ -f "$YAML" ] || { echo "[run_batch.sh] $YAML not found in repo root" >&2; exit 1; }
        OPS_TEXT="$(python3 - "$YAML" <<'PY'
import sys, yaml
with open(sys.argv[1]) as f:
    d = yaml.safe_load(f) or {}
ops = d.get("ops") or []
print(" ".join(op["name"] for op in ops))
PY
        )" || { echo "[run_batch.sh] failed to read $YAML" >&2; exit 1; }
        SCOPE_TAG="$SCOPE" ;;
    all|[1-9]|[1-9][0-9]*)
        # fuse category sliced into $BATCH_SIZE chunks (dataset.py order)
        OPS_TEXT="$(python3 - "$SCOPE" "$BATCH_SIZE" <<'PY'
import sys
from dataset import dataset
batch, size = sys.argv[1], int(sys.argv[2])
fuse = [op for op, m in dataset.items() if m.get("category") == "fuse"]
sel = fuse if batch == "all" else fuse[(int(batch) - 1) * size:int(batch) * size]
if not sel:
    sys.exit(f"[run_batch.sh] batch {batch} empty (fuse has {len(fuse)} ops)")
print(" ".join(sel))
PY
        )"
        SCOPE_TAG="fuse-$SCOPE" ;;
    *) echo "[run_batch.sh] unknown scope: $SCOPE (expect selected|smoke|<N>|all)" >&2; exit 1 ;;
esac

read -r -a OPS <<< "$OPS_TEXT"
[ "${#OPS[@]}" -eq 0 ] && { echo "[run_batch.sh] empty op list" >&2; exit 1; }

# ---- default model-name: claude-code-<scope>-<variant>; $MODEL overrides ----
DEFAULT_MODEL="claude-code-${SCOPE_TAG}${VTAG}"
MODEL="${MODEL:-$DEFAULT_MODEL}"

echo "==> Batch ${SCOPE_TAG} / ${VARIANT} / eval=${EVAL_STATUS}  (model=${MODEL}, ${#OPS[@]} ops, gen-workers=${WORKERS})"
python generate_with_cc_and_wiki.py \
    --model-name "$MODEL" \
    --strategy "$STRATEGY" \
    --runs "$RUNS" \
    --timeout "$TIMEOUT" \
    --gen-workers "$WORKERS" \
    $EFLAG \
    $DISABLE_FLAG \
    $VFLAG \
    --ops "${OPS[@]}"
echo "==> Batch ${SCOPE_TAG} / ${VARIANT} / eval=${EVAL_STATUS} done."
