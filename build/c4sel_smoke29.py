# -*- coding: utf-8 -*-
"""c4sel_smoke29：仪器炮包的「编译 + 不崩 + （对该包）语义是否保持」29 例扫描。

为什么另建（不改 `_suite_vec.py`）：
  `_suite_vec.py` 的判据是「A 列（标量链）== B 列（向量臂）逐字节相同」。本梯子有 4 发是
  **故意破坏语义**的仪器炮（delB/delC/delD/delE），跑它必然 FAIL —— 那是设计意图，不是 bug。
  本脚本换判据，只回答三件事：
    ① **编译过不过**（B 列；`RadiusGlobalCSR<2|3, false|true>` 四个显式实例化全编
       ⇒ DD=2/3 × f32/f16 四种形态都过编译器。A 列不跑：本梯子改动全在
       `#ifdef RADIUS_HAVE_VEC` 内，A 列根本不编译那个函数，跑了零信息）；
    ② **跑不崩**（29 例 × `bn=40` 判题拓扑，进程非零退出 / 超时 = 崩）；
    ③ **金标 PASS 数 + 与基线 B 列逐字节比**（delA 的预登记是「逐位语义保持」⇒ 必须 29/29 PASS、0 差异；
       delB~delE 预登记是「必错」⇒ 差异数只当「改动真的生效了」的旁证）。

复用的栈 = `build/v2202_suite/run_suite.py`（`SHIMBASE`+`SHIMTXT`+`INJ`+`DRVFIX`），
  与 `build/laneprobe.py` / `build/c4sel_count.py` 同一套；不用 `ab2dt.SHIM`（那份 shim 没有
  `Sort32`/`MrgSort`/`HardEvent::MTE2_S`，编不过现在的 cells 臂）。

用法：
  python -X utf8 -B build/c4sel_smoke29.py                    # 只标定基线
  python -X utf8 -B build/c4sel_smoke29.py v2390-delA ...      # 基线 + 逐包扫
"""
import io
import os
import subprocess
import sys
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS  # noqa: E402

ab = RS.ab
BASE = 'v2335-us4-fma'
BN = 40
OUTD = os.path.join(ROOT, 'build', 'c4sel_smoke')
os.makedirs(OUTD, exist_ok=True)

# 与 build/_suite_vec.py 逐字同表（29 例）。整表复制而不 import：那边的表在冻结脚本里，行号会漂。
CASES = [
    ('n256-d2-k8',         256,   33,  2, 8,  6.0,  'f32', False, False, 400),
    ('n257-d3-k32',        257,   97,  3, 32, 6.0,  'f32', False, False, 400),
    ('n1025-d2-k8',        1025,  33,  2, 8,  6.0,  'f32', False, False, 400),
    ('n1025-d3-k8',        1025,  33,  3, 8,  6.0,  'f32', False, False, 400),
    ('n1025-d3-f16-k32',   1025,  97,  3, 32, 6.0,  'f16', False, False, 400),
    ('n2048-d2-k8',        2048,  33,  2, 8,  6.0,  'f32', False, False, 400),
    ('n2049-d2-k16',       2049,  33,  2, 16, 6.0,  'f32', False, False, 400),
    ('n4097-d2-k8',        4097,  40,  2, 8,  6.0,  'f32', False, False, 400),
    ('n4097-d3-k8',        4097,  40,  3, 8,  6.0,  'f32', False, False, 400),
    ('n4097-d2-f16-k8',    4097,  40,  2, 8,  6.0,  'f16', False, False, 400),
    ('n4097-d3-k64',       4097,  40,  3, 64, 6.0,  'f32', False, False, 400),
    ('n16385-d2-k32',      16385, 33,  2, 32, 6.0,  'f32', False, False, 400),
    ('dense-d2-n4097',     4097,  33,  2, 8,  2.0,  'f32', False, False, 4),
    ('dense-d3-n1025',     1025,  97,  3, 8,  2.0,  'f32', False, False, 4),
    ('dense-f16-d2-n4097', 4097,  33,  2, 8,  2.0,  'f16', False, False, 4),
    ('fullk8-d2-n4097',    4097,  4097, 2, 8, 100.0, 'f32', False, True,  4),
    ('fullk64-d3-n1025',   1025,  1025, 3, 64, 100.0, 'f32', False, True,  4),
    ('r0-d2-n4097',        4097,  40,  2, 8,  0.0,  'f32', False, False, 400),
    ('r0-d3-n1025',        1025,  97,  3, 8,  0.0,  'f32', False, False, 400),
    ('ign-d2-n1025',       1025,  1025, 2, 16, 6.0, 'f32', True,  True,  400),
    ('ign-d3-n1025-f16',   1025,  1025, 3, 8,  6.0, 'f16', True,  True,  400),
    ('f16-d3-n4097-k32',   4097,  97,  3, 32, 6.0,  'f16', False, False, 400),
    ('f16-d2-n2049-k4',    2049,  33,  2, 4,  6.0,  'f16', False, False, 400),
    ('sparse-k64-d2-n2049',  2049, 33, 2, 64, 6.0,  'f32', False, False, 400),
    ('sparse-k128-d2-n2049', 2049, 33, 2, 128, 6.0, 'f32', False, False, 400),
    ('m75-k64-d2-n256',    256,  75,  2, 64, 6.0,  'f32', False, False, 400),
    ('m75-k128-d2-n256',   256,  75,  2, 128, 6.0, 'f32', False, False, 400),
    ('packmix-d2-n4097',   4097, 33,  2, 16, 6.0, 'f32', False, False, 200),
    ('packofl-d2-n4097',   4097, 33,  2, 16, 6.0, 'f32', False, False, 100),
]


def build_exe(pkg):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in RS.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg,
                                            'op_kernel', 'radius.cpp'))
    for old, new in RS.INJ:
        n = core.count(old)
        assert n == 1, 'INJ anchor %d: %s' % (n, old[:70])
        core = core.replace(old, new)
    parts = [
        '// auto (build/c4sel_smoke29.py)  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        RS.DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', RS.SHIMBASE, RS.SHIMTXT,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        core, RS.RUNTIME, drv,
    ]
    tu = os.path.join(OUTD, '_tu_smoke_%s.cpp' % pkg)
    exe = os.path.join(OUTD, '_smoke_%s.exe' % pkg)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    r = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', tu, '-o', exe],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if r.returncode != 0:
        sys.stderr.write((r.stdout or '')[-3000:] + (r.stderr or '')[-3000:])
        return None
    return exe


def scan(pkg, exe):
    res = {}
    for (name, n, m, d, k, r, dt, ign, same, half) in CASES:
        c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt,
                       seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                       same=same, bx=1, by=1, half=half)[1]
        out = os.path.join(OUTD, '%s.%s.bin' % (pkg, name))
        if os.path.exists(out):
            os.remove(out)
        raw, err = ab.run(exe, c, out, BN)
        if raw is None:
            res[name] = (None, False, (err or '')[-120:])
            continue
        ok, _msg, _det = RS.cmp_gold(raw, c)
        res[name] = (raw, ok, '')
    return res


def main():
    pkgs = sys.argv[1:]
    exeB = build_exe(BASE)
    if not exeB:
        return 2
    print('基线 %s : B 列编译 OK' % BASE)
    ref = scan(BASE, exeB)
    npass = sum(1 for v in ref.values() if v[1])
    ncrash = sum(1 for v in ref.values() if v[0] is None)
    print('基线 B 列：金标 PASS %d/%d，崩 %d' % (npass, len(CASES), ncrash))
    rc = 0
    for pkg in pkgs:
        exe = build_exe(pkg)
        print('\n== %s\n   编译: B=%s' % (pkg, 'OK' if exe else 'FAIL'))
        if not exe:
            rc = 2
            continue
        got = scan(pkg, exe)
        npass = sum(1 for v in got.values() if v[1])
        crash = [(k2, v[2]) for k2, v in got.items() if v[0] is None]
        nd, det = 0, []
        for (name, *_r) in CASES:
            a, b = ref[name][0], got[name][0]
            if a is None or b is None:
                continue
            if a != b:
                nd += 1
                if len(det) < 3:
                    lim = min(len(a), len(b))
                    pos = next((t for t in range(lim) if a[t] != b[t]), lim)
                    det.append('%s@%d' % (name, pos))
        print('   金标 PASS %d/%d ｜ 崩 %d %s'
              % (npass, len(CASES), len(crash), ('' if not crash else str(crash[:3]))))
        print('   与基线逐字节不同 %d/%d %s'
              % (nd, len(CASES), ('  首差例: ' + ', '.join(det)) if det else ''))
        if crash:
            rc = 1
    print('\nRESULT: %s' % ('OK' if rc == 0 else 'FAIL(rc=%d)' % rc))
    return rc


sys.exit(main())
