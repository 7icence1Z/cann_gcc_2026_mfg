import os
import subprocess
import sys

# path
project_root_path = os.getcwd()
ref_impl_base_path = f'{project_root_path}/reference'

# trial
max_turn = 1
num_correct_trials = 5
num_perf_trials = 100
num_warmup = 3

# LLM config
max_tokens = 8192
temperature = 0.0
top_p=1.0
num_completions=1

seed_num=1024

# Ascend compile related
# OP_ENGINEER_DIR can override the workspace path (used by parallel workers for isolation)
op_engineer_dir = os.environ.get('OP_ENGINEER_DIR', f'{project_root_path}/ascend_op_projects')
deploy_path = f'{op_engineer_dir}/opp'

# ascendc_device: 当前 NPU 的 SOC,用作 msopgen 编译目标(-c)和 result.json 的 hardware 字段。
# 自动探测(参考 run_cc_static.sh 的做法),不再硬编码——按错误 SOC 编译会导致运行时
# "binary_info_config.json of socVersion [...] does not support opType ..."。
# 优先级:环境变量 ASCENDC_DEVICE > acl.get_soc_name() 探测 > 默认值(无 NPU/未装 CANN 时回退)。
_ASCENDC_DEVICE_FALLBACK = 'ai_core-Ascend910B2'


def _detect_soc_name():
    """在独立子进程里调 acl.get_soc_name() 探测当前 NPU 的 SOC 名。

    放到子进程是为了隔离 acl 的初始化,避免干扰主进程后续的 torch_npu;
    探测失败(无 NPU / 未装 CANN,如纯生成场景)时返回 None。
    """
    probe = "import acl\nname = acl.get_soc_name()\nprint(name or '', end='')"
    try:
        proc = subprocess.run(
            [sys.executable, '-c', probe],
            capture_output=True, text=True, timeout=30,
        )
        return proc.stdout.strip() or None
    except Exception:
        return None


def _resolve_ascendc_device():
    override = os.environ.get('ASCENDC_DEVICE')
    if override:
        return override
    soc = _detect_soc_name()
    if soc:
        return f'ai_core-{soc}'
    return _ASCENDC_DEVICE_FALLBACK


ascendc_device = _resolve_ascendc_device()
