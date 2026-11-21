import io
import os
import shutil
import subprocess
import sys
import tarfile

V = '/workspace/dsh/variants/v441-mixprobe'
SRC = os.path.join(V, 'src')
PROJ = os.path.join(V, 'proj')
LOGS = os.path.join(V, 'logs')
PROBE = os.path.join(V, 'radius_probe.h')

OLD_BODY = (
    '    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);\n'
    '    (void)workspace;\n'
    '    REGISTER_TILING_DEFAULT(RadiusTilingData);\n'
    '    GET_TILING_DATA_WITH_STRUCT(RadiusTilingData, tiling_data, tiling);\n'
    '    KernelRadius<DT_X> op;\n'
    '    op.Init(x, y, ptr_x, ptr_y, out);\n'
    '    op.SetTiling(tiling_data);\n'
    '    op.Process();\n'
)

NEW_BODY = (
    '    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIC_1_2);   // [v441] probe: wake the AI Core\n'
    '    (void)workspace;\n'
    '    REGISTER_TILING_DEFAULT(RadiusTilingData);\n'
    '    GET_TILING_DATA_WITH_STRUCT(RadiusTilingData, tiling_data, tiling);\n'
    '    if ASCEND_IS_AIV {\n'
    '        KernelRadius<DT_X> op;\n'
    '        op.Init(x, y, ptr_x, ptr_y, out);\n'
    '        op.SetTiling(tiling_data);\n'
    '        op.Process();\n'
    '        radprobe::AivGate(workspace, out);   // [v441] AIV arm\n'
    '    } else {\n'
    '        radprobe::AicBody(workspace);        // [v441] AIC arm\n'
    '    }\n'
)


def step(msg):
    print('===== ' + msg + ' =====', flush=True)


def main():
    step('1. unpack v431 source')
    for d in (SRC, LOGS):
        if os.path.isdir(d):
            shutil.rmtree(d)
    if os.path.isdir(PROJ):
        shutil.rmtree(PROJ)
    os.makedirs(SRC)
    os.makedirs(LOGS)
    with tarfile.open(os.path.join(V, 'pkg.tar.gz'), 'r:gz') as t:
        t.extractall(SRC)
    for root, dirs, files in os.walk(SRC):
        for f in sorted(files):
            print('  ', os.path.relpath(os.path.join(root, f), SRC))

    step('2. splice probe')
    k = os.path.join(SRC, 'op_kernel', 'radius.cpp')
    h = os.path.join(SRC, 'op_host', 'radius.cpp')
    shutil.copyfile(PROBE, os.path.join(SRC, 'op_kernel', 'radius_probe.h'))

    s = io.open(k, encoding='utf-8', errors='surrogateescape').read()
    n0 = len(s)
    if s.count(OLD_BODY) != 1:
        print('FAIL: entry body occurs %d times' % s.count(OLD_BODY), flush=True)
        return 3
    s = s.replace(OLD_BODY, NEW_BODY)
    inc = '#include "kernel_operator.h"'
    if s.count(inc) != 1:
        print('FAIL: include line %d' % s.count(inc), flush=True)
        return 3
    s = s.replace(inc, inc + '\n#include "radius_probe.h"    // [v441] cube probe')
    io.open(k, 'w', encoding='utf-8', errors='surrogateescape').write(s)
    print('  kernel %d -> %d bytes' % (n0, len(s)), flush=True)

    t = io.open(h, encoding='utf-8', errors='surrogateescape').read()
    old = 'currentWorkspace[0] = 0;'
    if t.count(old) != 1:
        print('FAIL: workspace line %d' % t.count(old), flush=True)
        return 4
    t = t.replace(old, 'currentWorkspace[0] = 45056;   // [v441] probe scratch')
    io.open(h, 'w', encoding='utf-8', errors='surrogateescape').write(t)
    print('  host patched', flush=True)

    step('3. msopgen gen')
    log = open(os.path.join(LOGS, 'gen.log'), 'w')
    r = subprocess.run(['bash', '-lc',
                        'source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null; '
                        'msopgen gen -i ' + os.path.join(V, 'radius.json') +
                        ' -c ai_core-ascend910b3 -f aclnn -lan cpp -out ' + PROJ + ' -op Radius'],
                       stdout=log, stderr=subprocess.STDOUT)
    log.close()
    print('  gen rc=%d' % r.returncode, flush=True)
    if r.returncode != 0:
        print(io.open(os.path.join(LOGS, 'gen.log')).read()[-1500:], flush=True)
        return 5

    step('4. install sources')
    for rel in ('op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
                'op_kernel/tiling_key_radius.h', 'op_kernel/radius_probe.h',
                'op_host/radius.cpp'):
        shutil.copyfile(os.path.join(SRC, rel), os.path.join(PROJ, rel))
        print('  %-34s %7d B' % (rel, os.path.getsize(os.path.join(PROJ, rel))), flush=True)

    step('5. launch build detached')
    blog = os.path.join(LOGS, 'build.log')
    done = os.path.join(LOGS, 'build.done')
    for p in (blog, done):
        if os.path.exists(p):
            os.remove(p)
    cmd = ('source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null; '
           'cd ' + PROJ + '; bash build.sh > ' + blog + ' 2>&1; '
           'echo BUILD_RC=$? >> ' + blog + '; '
           'find ' + PROJ + ' -name "custom_opp_*.run" >> ' + blog + ' 2>&1; '
           'touch ' + done)
    env = dict(os.environ)
    subprocess.Popen(['setsid', 'bash', '-c', cmd], env=env,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)
    print('  launched', flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
