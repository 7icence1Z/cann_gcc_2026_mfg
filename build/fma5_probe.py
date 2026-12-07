# -*- coding: utf-8 -*-
"""fma5 · 执行计数探针（新脚本，非门禁）：证明 µs TU 里 `MulAddDst` 真的执行了。

只做两件事（不改任何冻结文件、不改包）：
  ① 在内存里给 TU 注入两个全局计数 `g_fma5_calls / g_fma5_lanes`，并插进包内
     `MulAddDst` 的 shim 函数体（`#if defined(FPGATE_LAND)` 那一段，真机不编）；
  ② 在 TU 末尾追加一个 static 析构器，退出时 fprintf 到 stderr。
跑法：python -X utf8 -B build/fma5_probe.py v2335-us4-fma
"""
import io
import os
import subprocess
import sys
import time

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build'))
import run_suite as rs          # noqa: E402
ab = rs.ab

DECL_ADD = ('static long long g_fma5_calls = 0;   // MulAddDst 调用次数（shim 内 +1/次）\n'
            'static long long g_fma5_lanes = 0;   // MulAddDst 覆盖 lane 数（shim 内 += count）\n')
DUMP_ADD = (
    '\nnamespace { struct Fma5Dump { ~Fma5Dump() {\n'
    '    fprintf(stderr, "FMA5 mad_calls=%lld mad_lanes=%lld\\n",\n'
    '        ::g_fma5_calls, ::g_fma5_lanes);\n'
    '} } g_fma5_dump; }\n')
# 包内 shim 的函数头（逐字锚点；只在 FPGATE_LAND 段里出现一次）
ANCHOR = ('                      const LocalTensor<float> &s1, uint32_t count)\n{\n')
INJECT = ANCHOR + ('    ++::g_fma5_calls; ::g_fma5_lanes += (long long)count;\n')


def build_exe_us(pkg, tag=''):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in rs.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX 锚点不唯一: %s' % old[:60]
        drv = drv.replace(old, new)
    subs = [
        ('RadiusRunRange<DD, FP16>(av[(size_t)bid]);',
         'RadiusRunRange<DD, FP16, true, false>(av[(size_t)bid]);'),
        ('const bool r = RadiusGlobalCSR<DD, FP16>(av[(size_t)bid], V2202Sync{&bar});',
         'const bool r = false; (void)bar; (void)av[(size_t)bid];'),
    ]
    for old, new in subs:
        assert drv.count(old) >= 1, 'µs TU 改写锚点不存在: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for old, new in rs.INJ:
        assert core.count(old) == 1, '插桩锚点命中 %d 次: %s' % (core.count(old), old[:70])
        core = core.replace(old, new)
    assert core.count(ANCHOR) == 1, 'fma5 计数锚点命中 %d 次' % core.count(ANCHOR)
    core = core.replace(ANCHOR, INJECT)
    parts = [
        '// 自动生成（build/fma5_probe.py, µs key）  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        rs.DECL + DECL_ADD,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1',
        rs.SHIMBASE + rs.SHIMTXT if isinstance(rs.SHIMBASE, str) else rs.SHIMBASE,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core,
        rs.RUNTIME,
        drv + rs.DUMP + DUMP_ADD,
    ]
    tu = os.path.join(rs.OUTD, '_tu_%s_fma5probe.cpp' % pkg)
    exe = os.path.join(rs.OUTD, '_%s_fma5probe.exe' % pkg)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    t0 = time.monotonic()
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    dt = time.monotonic() - t0
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败（fma5 probe）: %s' % pkg)
    return exe, dt


def main(argv):
    pkg = argv[1] if len(argv) > 1 and not argv[1].startswith('-') else 'v2335-us4-fma'
    rs.build_exe = build_exe_us
    os.makedirs(rs.OUTD, exist_ok=True)
    _orig_run = ab.run

    def run_echo(exe, case, out, bn=1, qblk=0, probe=0, bhead=0):
        raw, err = _orig_run(exe, case, out, bn, qblk, probe, bhead)
        for ln in (err or '').splitlines():
            if ln.startswith('FMA5'):
                print('        %s' % ln)
        return raw, err

    ab.run = run_echo          # rs.main 里 `ab.run(...)` 读的就是这个模块属性
    if '--c1' in argv:
        # 判题 c1 的精确形状（任务书给定）：m=75, K=32, D=3, fp16, n=2048, r=2.08, 单批,
        # 判题拓扑 blockDim=20。只替换本进程内的用例表，不碰冻结脚本。
        rs.CASES = [('c1-real-d3k32-f16', 2048, 75, 3, 32, 2.08, 'f16', 0, False, 400, 1, 1, (20,))]
        print('[fma5_probe] --c1：只跑判题 c1 精确形状（bn=20）')
    print('#' * 100)
    print('# fma5 探针：SMALL_US=1 / USE_CSR=0 + MulAddDst 执行计数')
    print('#' * 100)
    rc = rs.main([argv[0], pkg] + [a for a in argv[2:] if a.startswith('--')])
    print('[fma5_probe] rs.main 返回 %d；上面每行 `FMA5 mad_calls=...` = 该用例的融合乘加真实执行次数' % (rc + 0))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
