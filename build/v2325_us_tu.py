# -*- coding: utf-8 -*-
"""v2325-us4-slim 的 **µs TU** 门禁：同一套 34 用例，但把 `RadiusRunRange` 实例化成 (SMALL_US=1, USE_CSR=0)。

为什么必须单跑一遍：`build/v2202_suite/run_suite.py` 的驱动只写 `RadiusRunRange<DD, FP16>(a)`，
即 `SMALL_US=false, USE_CSR=false` —— 那是 **ms 家族**的 key。
⇒ 34/34 PASS **完全没有编译/执行 µs TU**，而 v2325 的三处删改里第 ③ 项正好只影响 µs TU
（AGENTS §9 ⑳ 那条盲点的同类：门禁全绿只等于"别的 key 自比自"）。

用法: python -X utf8 -B build/v2325_us_tu.py v2325-us4-slim [--keep]
预期: 34/34 PASS；末行 `RESULT: FAIL（一次 Sort32 都没跑…）` 是**构造性**的
（CSR/排序链不在 µs key 里，本来就不该跑），不是缺陷。
"""
import io
import os
import sys
import time
import subprocess

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build'))
import run_suite as rs          # noqa: E402
ab = rs.ab


def build_exe_us(pkg, tag=''):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in rs.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX 锚点不唯一: %s' % old[:60]
        drv = drv.replace(old, new)
    # ---- 本脚本的两处改写：µs key ----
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
    parts = [
        '// 自动生成，勿手改（build/v2325_us_tu.py, µs key）  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        '// [v2325_us_tu] 本 TU 只实例化 SMALL_US=1 / USE_CSR=0（µs 家族）',
        rs.DECL,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1',
        rs.SHIMBASE + rs.SHIMTXT if isinstance(rs.SHIMBASE, str) else rs.SHIMBASE,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core,
        rs.RUNTIME,
        drv + rs.DUMP,
    ]
    tu = os.path.join(rs.OUTD, '_tu_%s_us.cpp' % pkg)
    exe = os.path.join(rs.OUTD, '_%s_us.exe' % pkg)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    t0 = time.monotonic()
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    dt = time.monotonic() - t0
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败（µs TU）: %s' % pkg)
    return exe, dt


def main(argv):
    pkg = argv[1] if len(argv) > 1 and not argv[1].startswith('-') else 'v2325-us4-slim'
    rs.build_exe = build_exe_us
    os.makedirs(rs.OUTD, exist_ok=True)
    print('#' * 100)
    print('# µs TU 门禁：SMALL_US=1 / USE_CSR=0（34 用例同一套）')
    print('#' * 100)
    rc = rs.main([argv[0], pkg] + [a for a in argv[2:] if a.startswith('--')])
    # `sort32 == 0` 在这条 key 上是构造性的 ⇒ 只认"逐例 PASS 计数"
    print('')
    print('[v2325_us_tu] rs.main 返回 %d（末行若为「一次 Sort32 都没跑」属预期：'
          '排序链不在 µs key 里）' % rc)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
