# -*- coding: utf-8 -*-
"""v2278-c6-rowdirect 的 `bn=40` 扩展矩阵 + 40 核逐核计数（新建脚本，不改任何冻结文件）。

复用 `build/v2202_suite/run_suite.py` 的编译/驱动/golden 机制（importlib 加载，只**追加**插桩，
`INJ`/`DECL` 是模块级可变量，落盘文件一个字节都不改）。

判据（每例全中才算过）：
  ① golden 逐字节一致；② 40 条 `@@K` 行 ⇒ 40/40 核 `kDir=1`；③ 每核 `stB=0`；
  ④ `Σnq == m`；⑤ `@@S6`/`@@GW`/`@@RS` 计数全 0（Stage 6、gST 写、`RADIUS_ROWSCAL(a.o1)` 都没跑）。

用法：python -B build\v2278_ext_b40.py [--big]
"""
import importlib.util
import io
import os
import re
import sys
import zlib

import numpy as np

ROOT = r'D:\cann_gcc_2026_mfg'
os.chdir(ROOT)
PKG = 'v2278-c6-rowdirect'
spec = importlib.util.spec_from_file_location('rs', os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py'))
rs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rs)
ab = rs.ab

BIG = '--big' in sys.argv
rs.INJ = list(rs.INJ)

# ---------- 插桩：只追加，不动任何冻结文件 ----------
rs.DECL = '#include <cstdio>\n' + rs.DECL

INJ_K = (
    '{ static int _k = 0; if (_k < 40) { ++_k; '
    'fprintf(stderr, "@@K bid=%d nq=%d q0=%d kDir=%d kScal=%d stB=%llu kW=%d halo=%d k=%d m=%d n=%d\\n", '
    '(int)a.bid, (int)nq, (int)q0, (int)kDir, (int)kScal, (unsigned long long)stB, (int)kW, (int)useHalo, '
    '(int)a.k, (int)a.m, (int)a.n); fflush(stderr); } }\n    '
)
INJ_S6 = ('{ fprintf(stderr, "@@S6 bid=%d\\n", (int)a.bid); fflush(stderr); }\n            ')
INJ_GW = ('{ fprintf(stderr, "@@GW bid=%d\\n", (int)a.bid); fflush(stderr); }\n            ')
INJ_RS = ('{ fprintf(stderr, "@@RS bid=%d\\n", (int)a.bid); fflush(stderr); }\n            ')


def add(old, new, must):
    """往 rs.INJ 里追加一对（build_exe 会 assert 锚点唯一）。"""
    rs.INJ.append((old, new))
    return old, must


# ① 每核选档 + nq（锚点：阶段 6 注释行；此处 kDir/stB/q0/nq 全部在作用域内）
rs.INJ.append(('    // ================= 阶段 6：读本核行区间的 cnt',
               '    ' + INJ_K + '// ================= 阶段 6：读本核行区间的 cnt'))
# ② Stage 6 真跑的标记（kDir 下不该出现）
rs.INJ.append(('            DataCopyPad(u.row32, gST[(uint32_t)((q0 + tb) * rst)],', INJ_S6 + 'DataCopyPad(u.row32, gST[(uint32_t)((q0 + tb) * rst)],'))
# ③ 四条腿的 gST 写（kDir 下不该出现，出现即 0 字节 stB 越界）
for leg in ('DataCopyPad(gST[(uint32_t)(qi * rst)], u.row32,',):
    rs.INJ.append((leg, 'REPLACE_ALL_GST') if False else (leg, INJ_GW + leg))
# ④ RADIUS_ROWSCAL(a.o1, ...)（kDir 下不该出现）
rs.INJ.append(('RADIUS_ROWSCAL(a.o1,', INJ_RS + 'RADIUS_ROWSCAL(a.o1,'))

# 上面 ③④ 的锚点不唯一 ⇒ 用 apply-by-count 的自定义替换层替代（build_exe 只支持「唯一锚点」）


def build_exe_multi(pkg, tag='', multi=()):
    """同 run_suite.build_exe，但对 multi 里的 (old,new) 做**全量**替换（不限次数）。"""
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in rs.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX 锚点: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for old, new in rs.INJ:
        assert core.count(old) == 1, 'INJ 锚点命中 %d 次: %s' % (core.count(old), old[:70])
        core = core.replace(old, new)
    for old, new in multi:
        n = core.count(old)
        assert n >= 1, 'multi 锚点不存在: %s' % old[:60]
        core = core.replace(old, new)
    parts = [
        '// 自动生成（build/v2278_ext_b40.py）  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        rs.DECL,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1',
        rs.SHIMBASE, rs.SHIMTXT,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core,
        rs.RUNTIME,
        drv + rs.DUMP,
    ]
    tu = os.path.join(rs.OUTD, '_tu_%s%s.cpp' % (pkg, tag))
    exe = os.path.join(rs.OUTD, '_%s%s.exe' % (pkg, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    import subprocess
    import time
    t0 = time.monotonic()
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    dt = time.monotonic() - t0
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % pkg)
    return exe, dt


MULTI = [('DataCopyPad(gST[(uint32_t)(qi * rst)], u.row32,', INJ_GW + 'DataCopyPad(gST[(uint32_t)(qi * rst)], u.row32,')]
# ③④ 的唯一锚点版本从 INJ 里摘掉，改由 MULTI 全量替换（RowScal 也全量）
rs.INJ = [t for t in rs.INJ if t[0] not in ('DataCopyPad(gST[(uint32_t)(qi * rst)], u.row32,', 'RADIUS_ROWSCAL(a.o1,')]
MULTI.append(('RADIUS_ROWSCAL(a.o1,', INJ_RS + 'RADIUS_ROWSCAL(a.o1,'))

# ---------- 矩阵 ----------
CASES = []
for k in (10, 12, 20, 28):
    CASES.append(('ext-k%-2d-m4096-n8k' % k, 8192, 4096, k, 6.0, 0))
CASES += [
    ('ext-k12-m4320-n8k', 8192, 4320, 12, 6.0, 0),
    ('ext-k20-m4320-n8k', 8192, 4320, 20, 6.0, 0),
    ('ext-k28-m4320-n8k', 8192, 4320, 28, 6.0, 0),
    ('ext-k12-m8192-n6k', 6144, 8192, 12, 6.0, 0),
    ('ext-k20-m8192-n6k', 6144, 8192, 20, 6.0, 0),
    ('ext-k28-m8192-n8k', 8192, 8192, 28, 6.0, 0),
    ('ext-k12-m4096-sparse', 8192, 4096, 12, 0.126, 0),
    ('ext-k12-m4096-dense', 8192, 4096, 12, 2.0, 0),
    ('ext-k12-m4096-ign', 8192, 4096, 12, 6.0, 1),
]
if BIG:
    CASES.append(('ext-k12-m20480-n8k', 8192, 20480, 12, 2.0, 0))

RE_K = re.compile(r'@@K bid=(-?\d+) nq=(\d+) q0=(-?\d+) kDir=(\d) kScal=(\d) stB=(\d+) kW=(\d) halo=(\d) k=(\d+) m=(\d+) n=(\d+)')


def main():
    os.makedirs(rs.OUTD, exist_ok=True)
    exe, cdt = build_exe_multi(PKG, '_ext')
    print('编译: OK %.2f s' % cdt)
    allok = True
    rows = []
    for name, n, m, k, r, ign in CASES:
        case = ab.case_of(name, n, m, 2, k, r, ign=bool(ign), dtype='f32',
                          seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                          nohit=False, same=False, bx=1, by=1, half=400)[1]
        out = os.path.join(rs.OUTD, '%s_%s_b40.txt' % (PKG, name))
        raw, err = ab.run(exe, case, out, 40)
        if raw is None:
            print('%-24s FAIL CRASH %s' % (name, (err or '')[-160:]))
            allok = False
            continue
        ok, msg, det = rs.cmp_gold(raw, case)
        ks = [tuple(int(x) for x in t) for t in RE_K.findall(err or '')]
        nc = len(ks)
        nk = sum(1 for t in ks if t[3] == 1)
        allstb0 = all(t[5] == 0 for t in ks)
        sumnq = sum(t[1] for t in ks)
        s6 = (err or '').count('@@S6')
        gw = (err or '').count('@@GW')
        rsx = (err or '').count('@@RS')
        # `k % 4 == 0` 是行直写臂（要求 40/40 核 kDir=1）；其余 k 是对照组（要求 0/40 核 kDir=1）
        want = 40 if (k % 4) == 0 else 0
        good = bool(ok) and nc == 40 and nk == want and allstb0 and sumnq == m and s6 == 0 and gw == 0 and rsx == 0
        allok = allok and good
        rows.append((name, n, m, k, r, ign, ok, nc, nk, allstb0, sumnq, s6, gw, rsx, good))
        print('%-22s n=%-5d m=%-5d k=%-2d r=%-5.3f ign=%d | gold=%-5s 核=%2d kDir=%2d stB0=%-5s '
              'Snq=%5d/%5d S6=%d gW=%d RS=%d %s%s' % (
                  name, n, m, k, r, ign, 'OK' if ok else 'DIFF', nc, nk, allstb0,
                  sumnq, m, s6, gw, rsx, 'PASS' if good else 'FAIL',
                  ('' if ok else '  ' + (det or msg)[:90])))
    print('-' * 118)
    print('扩展矩阵 %d/%d PASS   (%s)' % (sum(1 for x in rows if x[14]), len(rows), PKG))
    print('RESULT: %s' % ('PASS' if allok and rows else 'FAIL'))
    return 0 if (allok and rows) else 1


if __name__ == '__main__':
    sys.exit(main())
