#!/usr/bin/env bash
# 上板静态评测入口。
#
# SOC 探测已统一下沉到 config.py(ascendc_device 现为自动探测,不再硬编码,
# 也不再由本脚本回写 config.py)。本脚本据 config.py 探测到的 SOC,做两件
# config.py 管不到、但换 SOC 时必须做的事:
#   1. 清理上次为别的 SOC 部署/编译的残留(opp 包 + 算子工程目录),否则 aclnn
#      运行时仍会用旧 SOC 的 binary_info_config.json;
#   2. 把已生成 .txt 里硬编码的 AddConfig("ascend910b") 归一化到当前 SOC family
#      —— LLM 按 A2 few-shot 学的,opbuild 读 host 源决定生成哪份 ops-info,写错
#      kernel 编译目标不触发、整个 binary 阶段会静默跳过。
#
# 需要绑定特定 NPU 时,自行 `export ASCEND_RT_VISIBLE_DEVICES=...` 后再调本脚本。

set -u

model_name="claude-code-static"            # 输出子目录名
STRATEGY="${STRATEGY:-add_shot}"
CATEGORIES="${CATEGORIES:-fuse}"            # 默认测 fuse 类
RUNS="${RUNS:-1}"                          # 跑一次,看 pass@1
# 显式算子列表 (空格分隔)。web 侧用它精确指定要跑哪几个算子;
# 留空则按 CATEGORIES 走全量评测,保留独立运行时的兼容行为。
OPS="${OPS:-}"

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "${SCRIPT_DIR}"                         # config.project_root_path = os.getcwd()
OP_PROJ_DIR="${SCRIPT_DIR}/ascend_op_projects"
CPP_EXT_DIR="${OP_PROJ_DIR}/CppExtension"

# 单一事实来源:从 config.py 取自动探测到的 ascendc_device(形如 ai_core-Ascend910_9362)
ASCENDC_DEVICE="$(python3 -c 'from config import ascendc_device; print(ascendc_device)' 2>/dev/null || true)"
DETECTED_SOC="${ASCENDC_DEVICE#ai_core-}"

if [ -n "${ASCENDC_DEVICE}" ] && [ "${DETECTED_SOC}" != "${ASCENDC_DEVICE}" ]; then
    echo "[run_cc_static.sh] ascendc_device (auto-detected by config.py) = ${ASCENDC_DEVICE}"

    # 清理可能为别的 SOC 部署/编译的残留(每次都清,保证不串 SOC)
    rm -rf "${OP_PROJ_DIR}/opp"
    find "${OP_PROJ_DIR}" -mindepth 1 -maxdepth 1 -type d ! -name CppExtension -exec rm -rf {} +

    # SOC 名 -> opbuild/cmake 用的 soc 家族。只覆盖目前在用的芯片,其它可按需补充。
    case "${DETECTED_SOC}" in
        Ascend910_93*) DESIRED_FAMILY=ascend910_93 ;;
        Ascend910_95*) DESIRED_FAMILY=ascend910_95 ;;
        Ascend910_55*) DESIRED_FAMILY=ascend910_55 ;;
        Ascend910_96*) DESIRED_FAMILY=ascend910_96 ;;
        Ascend910B*)   DESIRED_FAMILY=ascend910b ;;
        Ascend910A*)   DESIRED_FAMILY=ascend910 ;;
        Ascend310P*)   DESIRED_FAMILY=ascend310p ;;
        Ascend310B*)   DESIRED_FAMILY=ascend310b ;;
        *)             DESIRED_FAMILY="" ;;
    esac

    if [ -n "${DESIRED_FAMILY}" ] && [ -d "${SCRIPT_DIR}/output" ]; then
        echo "[run_cc_static.sh] Normalizing AddConfig(...) in generated .txt to '${DESIRED_FAMILY}'"
        find "${SCRIPT_DIR}/output" -type f -name "*.txt" \
            -exec sed -i "s|AddConfig(\"ascend910[^\"]*\")|AddConfig(\"${DESIRED_FAMILY}\")|g" {} +
    fi
else
    echo "[run_cc_static.sh] WARNING: 无法从 config.py 解析 ascendc_device,跳过 SOC 残留清理与 AddConfig 归一化"
fi

# 清理 CppExtension 残留产物:dist/ 里的旧 wheel(如 cp313)会让当前环境
# `pip install *.whl` 失败,使每个算子的 pybind 阶段失败
rm -rf "${CPP_EXT_DIR}/dist" "${CPP_EXT_DIR}/build" "${CPP_EXT_DIR}/custom_ops.egg-info"

EVAL_OPS_ARGS=()
if [ -n "${OPS}" ]; then
    # shellcheck disable=SC2206
    EVAL_OPS_ARGS=(--ops ${OPS})
fi

python evaluation.py \
        --model "${model_name}" \
        --strategy "${STRATEGY}" \
        --categories ${CATEGORIES} \
        --runs "${RUNS}" \
        "${EVAL_OPS_ARGS[@]}"
