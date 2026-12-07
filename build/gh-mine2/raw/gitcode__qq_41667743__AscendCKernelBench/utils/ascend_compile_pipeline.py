import logging
import os
import re
import shutil
import subprocess

from config import op_engineer_dir, deploy_path, ascendc_device, project_root_path
from utils.utils import underscore_to_pascalcase


logger = logging.getLogger(__name__)


def _format_subprocess_output(stdout, stderr):
    return f"[STDOUT]\n{stdout or ''}\n[STDERR]\n{stderr or ''}"


# SOC -> opbuild family map; mirrors run_cc_static.sh's case block.
# Only covers chips currently in use; extend as needed.
_SOC_FAMILY_PATTERNS = [
    (re.compile(r'Ascend910_93'), 'ascend910_93'),
    (re.compile(r'Ascend910_95'), 'ascend910_95'),
    (re.compile(r'Ascend910_55'), 'ascend910_55'),
    (re.compile(r'Ascend910_96'), 'ascend910_96'),
    (re.compile(r'Ascend910B'),   'ascend910b'),
    (re.compile(r'Ascend910A'),   'ascend910'),
    (re.compile(r'Ascend310P'),   'ascend310p'),
    (re.compile(r'Ascend310B'),   'ascend310b'),
]


def _resolve_soc_family():
    """Derive opbuild SOC family from `config.ascendc_device`
    (e.g. `ai_core-Ascend910_9362` → `ascend910_93`). Returns None on no match."""
    soc = ascendc_device.replace('ai_core-', '', 1)
    for pat, fam in _SOC_FAMILY_PATTERNS:
        if pat.search(soc):
            return fam
    return None


def _normalize_addconfig(host_operator_src):
    """Rewrite hardcoded `AddConfig("ascend910b")` in LLM-generated host code to the
    detected SOC family. LLM training data is A2-centric so it always emits
    `ascend910b`; opbuild reads the host source to pick the matching
    `aic-<family>-ops-info.ini`, and a mismatched family makes the entire binary
    build silently skip kernel compilation. Mirrors `run_cc_static.sh`'s sed."""
    family = _resolve_soc_family()
    if not family:
        return host_operator_src
    return re.sub(r'AddConfig\("ascend910[^"]*"\)', f'AddConfig("{family}")', host_operator_src)


def _inject_kernel_include_paths(target_directory, include_paths):
    if not include_paths:
        return

    cmake_path = os.path.join(target_directory, "op_kernel", "CMakeLists.txt")
    if not os.path.exists(cmake_path):
        return

    with open(cmake_path, "r") as f:
        cmake_src = f.read()

    include_lines = []
    for include_path in include_paths:
        if not include_path:
            continue
        include_line = f"add_ops_compile_options(ALL OPTIONS -I{include_path})"
        if include_line not in cmake_src:
            include_lines.append(include_line)

    if not include_lines:
        return

    injected = "\n".join(include_lines)
    if "add_kernels_compile()" in cmake_src:
        cmake_src = cmake_src.replace("add_kernels_compile()", f"{injected}\nadd_kernels_compile()", 1)
    else:
        cmake_src = f"{cmake_src.rstrip()}\n{injected}\n"

    with open(cmake_path, "w") as f:
        f.write(cmake_src)



def ascend_compile(generated_code, op, context, extra_kernel_include_paths=None):
    op = op + '_custom'
    op_capital=underscore_to_pascalcase(op)
    target_directory=os.path.join(op_engineer_dir, op_capital)
    
    try:
        compile(generated_code, "<string>", "exec")
        exec(generated_code, context)  # For Python, use exec() (be careful with untrusted code)
    except Exception as e:
        raise Exception(f'Error in generated code {e}')

    # Normalize hardcoded AddConfig("ascend910b") in the LLM-generated host source
    # to the detected SOC family so opbuild emits the right ops-info file. Without
    # this, gen+eval inline paths (no run_cc_static.sh wrapper) silently fail
    # binary compilation on every non-A2 SOC.
    hsrc = context.get('host_operator_src')
    if hsrc:
        context['host_operator_src'] = _normalize_addconfig(hsrc)

    # create ascendc project
    if os.path.exists(os.path.join(op_engineer_dir, op_capital)):
        logger.info("Operator project already exists, deleted")
        shutil.rmtree(os.path.join(op_engineer_dir, op_capital))
    with open(os.path.join(op_engineer_dir, f'{op}.json'), 'w') as f:
        f.write(context.get('project_json_src'))
    try:
        logger.info("Begin create operator project")
        os.chdir(op_engineer_dir)
        result = subprocess.run(["msopgen", 'gen', '-i', f'{op}.json', '-c', ascendc_device, '-lan', 'cpp', '-out', op_capital], check=True, capture_output=True, text=True)
        logger.info("Create operator project succeeded")
    except subprocess.CalledProcessError as e:
        logger.error("Create operator project failed!")
        error_output = _format_subprocess_output(e.stdout, e.stderr)
        logger.error(error_output)
        feedback = f'Exit Code: {e.returncode}\nError Output:\n{error_output}'
        raise Exception(feedback)

    # write code to specific location
    with open(os.path.join(target_directory, 'op_host', f'{op}_tiling.h'), 'w') as f:
        f.write(context.get('host_tiling_src'))

    with open(os.path.join(target_directory, 'op_host', f'{op}.cpp'), 'w') as f:
        f.write(context.get('host_operator_src'))

    _inject_kernel_include_paths(target_directory, extra_kernel_include_paths)

    with open(os.path.join(target_directory, 'op_kernel', f'{op}.cpp'), 'w') as f:
        f.write(context.get('kernel_src'))

    with open(os.path.join(op_engineer_dir, 'CppExtension', 'csrc', f'op.cpp'), 'w') as f:
        f.write(context.get('python_bind_src'))

    try:
        environ_varible = 'ASCEND_CUSTOM_OPP_PATH' # this varible will purturb build if set
        os.environ.pop(environ_varible, None)
        logger.info("Begin build")
        os.chdir(target_directory)
        result = subprocess.run(["./build.sh"], check=True, capture_output=True, text=True)
        logger.info("Build succeeded")
    except subprocess.CalledProcessError as e:
        logger.error("Build failed!")
        error_output = _format_subprocess_output(e.stdout, e.stderr)
        logger.error(error_output)
        feedback = f'Exit Code: {e.returncode}\nError Output:\n{error_output}'
        raise Exception(feedback)



    # Wipe the per-workspace opp install dir before deploying. The CANN .run
    # installer doesn't always cleanly evict aclnn symbols from prior ops, which
    # manifests in parallel evaluation as
    #   `aclnn<Op>Custom ... not in libopapi.so`
    # when a worker reuses its workspace across ops.
    custom_install_dir = os.path.join(deploy_path, 'vendors', 'customize')
    if os.path.exists(custom_install_dir):
        shutil.rmtree(custom_install_dir)

    try:
        logger.info("Begin deploy")
        os.chdir(os.path.join(target_directory, 'build_out'))
        import glob
        run_files = glob.glob("custom_opp_*.run")
        if not run_files:
            raise FileNotFoundError("No custom_opp_*.run file found in build_out")
        run_file = run_files[0]
        result = subprocess.run([f"./{run_file}"], check=True, capture_output=True, text=True)
        logger.info("Deploy succeeded")
    except subprocess.CalledProcessError as e:
        logger.error("Deploy failed!")
        error_output = _format_subprocess_output(e.stdout, e.stderr)
        logger.error(error_output)
        feedback = f'Exit Code: {e.returncode}\nError Output:\n{error_output}'
        raise Exception(feedback)



    try:
        logger.info("Begin pybind")
        os.chdir(os.path.join(op_engineer_dir, 'CppExtension'))
        result = subprocess.run(['bash', "build_and_run.sh"], check=True, capture_output=True, text=True)
        logger.info("Pybind succeeded")
    except subprocess.CalledProcessError as e:
        logger.error("Pybind failed!")
        error_output = _format_subprocess_output(e.stdout, e.stderr)
        logger.error(error_output)
        feedback = f'Exit Code: {e.returncode}\nError Output:\n{error_output}'
        raise Exception(feedback)

    # Update ASCEND_CUSTOM_OPP_PATH (must follow op_engineer_dir for per-worker isolation)
    custom_opp_path = f"{deploy_path}/vendors/customize"
    os.environ["ASCEND_CUSTOM_OPP_PATH"] = custom_opp_path

    # Update LD_LIBRARY_PATH — use op_engineer_dir as the sentinel so each worker's
    # unique workspace path gets injected exactly once.
    custom_lib_path = f"{deploy_path}/vendors/customize/op_api/lib/"
    existing_ld_path = os.environ.get("LD_LIBRARY_PATH", "")
    if custom_lib_path not in existing_ld_path:
        os.environ["LD_LIBRARY_PATH"] = f"{custom_lib_path}:{existing_ld_path}"
    
    try:
        compile(context['model_src'], "<string>", "exec")
        exec(context['model_src'], context)  # For Python, use exec() (be careful with untrusted code)
    except Exception as e:
        raise Exception(f'Error in generated code {e}')

    os.chdir(project_root_path)



if __name__ == '__main__':
    import torch
    import torch_npu
    import custom_ops_lib
    op = 'relu'
    generated_method = getattr(custom_ops_lib, op)
