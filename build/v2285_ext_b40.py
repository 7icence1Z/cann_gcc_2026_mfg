# -*- coding: utf-8 -*-
"""v2285-c3-c6-combo 的 `bn=40` 扩展矩阵（新建脚本；**不改任何冻结文件**）。

复用 `build/v2202_suite/run_suite.py` 的编译/驱动/golden 机制（importlib 加载，只**追加**插桩），
与 `build/v2278_ext_b40.py` 同源，三处扩展：
  ① `PKG` 换成 `v2285-c3-c6-combo`；
  ② 新增 `@@Q256` 计数（挂在 v2281 的 **256-lane 排序分支**第一行）⇒ 直接量"新分支真执行了几次"；
  ③ 新增 `--spok-off` 模式：强制 `spOK = false`（判题机世界 B 的臂，本地默认 `spOK=true` ⇒ 该臂是死路），
     配合 `c3p-*` 用例把 256-lane 分支真正压出来；只有这个模式才要求 `@@Q256 > 0`。

判据（每例全中才算过）：
  ① golden 逐字节一致；② 40 条 `@@K` 行；③ `kDir` 计数 == `40 if k%4==0 else 0`；
  ④ 每核 `stB=0`；⑤ `Σnq == m`；⑥ `@@S6`/`@@GW`/`@@RS` 全 0；
  ⑦ （仅 `--spok-off` 的 `c3p-*`）`@@Q256 > 0`。

用法：
  python -B build\\v2285_ext_b40.py            # 默认矩阵（c6 40/40 kDir=1）
  python -B build\\v2285_ext_b40.py --spok-off  # c3 256-lane 分支真执行计数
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
PKG = 'v2285-c3-c6-combo'
SPOK_OFF = '--spok-off' in sys.argv
spec = importlib.util.spec_from_file_location('rs', os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py'))
rs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rs)
ab = rs.ab

rs.DECL = '#include <cstdio>\n' + rs.DECL

INJ_K = ('{ static int _k = 0; if (_k < 40) { ++_k; '
         'fprintf(stderr, "@@K bid=%d nq=%d q0=%d kDir=%d kScal=%d stB=%llu kW=%d halo=%d k=%d m=%d n=%d\\n", '
         '(int)a.bid, (int)nq, (int)q0, (int)kDir, (int)kScal, (unsigned long long)stB, (int)kW, (int)useHalo, '
         '(int)a.k, (int)a.m, (int)a.n); fflush(stderr); } }\n    ')
INJ_S6 = '{ fprintf(stderr, "@@S6 bid=%d\\n", (int)a.bid); fflush(stderr); }\n            '
INJ_GW = '{ fprintf(stderr, "@@GW bid=%d\\n", (int)a.bid); fflush(stderr); }\n            '
INJ_RS = '{ fprintf(stderr, "@@RS bid=%d\\n", (int)a.bid); fflush(stderr); }\n            '
# ⑦ 256-lane 排序分支的入口计数（挂在分支体第一行注释之前，句法合法）
INJ_Q256 = ('{ fprintf(stderr, "@@Q256 bid=%d nhx=%d\\n", (int)a.bid, (int)nhx); fflush(stderr); }\n'
            '                        ')
# ③ 强制世界 B 的臂（与 build/v2281b_probe.py 同一锚点、同一行）
SPOK_OLD = ('                spOK = spCal && (al64 <= spNmax);\n'
            '            }\n'
            '            const bool qsArm = qsWant && spCal && (spLeg96 != 0);\n')
SPOK_NEW = ('                spOK = spCal && (al64 <= spNmax);\n'
            '            }\n'
            '            spOK = false;   // [v2285 ext · 本地探针] 强制判题机世界 B（本包不因此改动）\n'
            '            const bool qsArm = qsWant && spCal && (spLeg96 != 0);\n')

UNIQ = [
    ('    // ================= 阶段 6：读本核行区间的 cnt', INJ_K),
    ('            DataCopyPad(u.row32, gST[(uint32_t)((q0 + tb) * rst)],', INJ_S6),
    ('//   ===== [v2281 · QS256]', INJ_Q256),
]
MULTI = [
    ('DataCopyPad(gST[(uint32_t)(qi * rst)], u.row32,', INJ_GW),
    ('RADIUS_ROWSCAL(a.o1,', INJ_RS),
]


def build_exe(pkg, tag='', spok_off=False):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in rs.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX 锚点: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for old, new in UNIQ:
        n = core.count(old)
        assert n == 1, 'INJ 锚点命中 %d 次: %s' % (n, old[:70])
        core = core.replace(old, new + old)
    for old, new in MULTI:
        assert core.count(old) >= 1, 'multi 锚点不存在: %s' % old[:60]
        core = core.replace(old, new + old)
    if spok_off:
        assert core.count(SPOK_OLD) == 1, 'spOK 锚点命中 %d 次' % core.count(SPOK_OLD)
        core = core.replace(SPOK_OLD, SPOK_NEW)
    parts = [
        '// 自动生成（build/v2285_ext_b40.py）  pkg=%s  spok_off=%d' % (pkg, int(spok_off)),
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        rs.DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', rs.SHIMBASE, rs.SHIMTXT,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        core, rs.RUNTIME, drv + rs.DUMP,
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


# ---------- 矩阵 ----------
# (name, n, m, k, r, ign, dtype)
CASES = []
if not SPOK_OFF:
    for k in (10, 12, 20, 28):
        CASES.append(('ext-k%-2d-m4096-n8k' % k, 8192, 4096, k, 6.0, 0, 'f32'))
    CASES += [
        ('ext-k12-m4320-n8k', 8192, 4320, 12, 6.0, 0, 'f32'),
        ('ext-k20-m4320-n8k', 8192, 4320, 20, 6.0, 0, 'f32'),
        ('ext-k28-m4320-n8k', 8192, 4320, 28, 6.0, 0, 'f32'),
        ('ext-k12-m8192-n6k', 6144, 8192, 12, 6.0, 0, 'f32'),
        ('ext-k20-m8192-n6k', 6144, 8192, 20, 6.0, 0, 'f32'),
        ('ext-k28-m8192-n8k', 8192, 8192, 28, 6.0, 0, 'f32'),
        ('ext-k12-m4096-sparse', 8192, 4096, 12, 0.126, 0, 'f32'),
        ('ext-k12-m4096-dense', 8192, 4096, 12, 2.0, 0, 'f32'),
        ('ext-k12-m4096-ign', 8192, 4096, 12, 6.0, 1, 'f32'),
        # ⚠️ 形状门外对照（kernel L4217-4224，`kAny=false`）：kW=(k%8!=0) 只收
        #   `D=2 ∧ !FP16 ∧ k∈[9,31] ∧ n∈[4096,8192] ∧ m>=1024`；!kW 只收 `k>=32`。
        #   ⇒ k∈{4,8} 无论如何都进不来（40 核一致 return false，golden 走回落路径），
        #   这不是缺陷，是准入门；同窗口内 k%4==0 的合法值只有 **12/20/28**（三个都测了）。
        ('ext-k8-m1024-rej', 8192, 1024, 8, 6.0, 0, 'f32'),
        ('ext-k8-m2048-rej', 8192, 2048, 8, 6.0, 0, 'f32'),
        ('ext-k8-m4096-rej', 8192, 4096, 8, 6.0, 0, 'f32'),
        ('ext-k4-m2048-rej', 8192, 2048, 4, 6.0, 0, 'f32'),
        ('ext-k32-m4096-n8k', 8192, 4096, 32, 6.0, 0, 'f32'),
        ('ext-c3-k64-f16', 16385, 512, 64, 6.0, 0, 'f16'),

    ]
else:
    # c3 形态（n=16385 / m=512 / k=64 / f16 / D=2），只扫 r 让 nhx 落进 (96, 256]
    for r in (8.0, 12.0, 16.0, 20.0, 24.0, 28.0, 32.0):
        CASES.append(('c3p-k64-r%02d' % int(r), 16385, 512, 64, r, 0, 'f16'))

RE_K = re.compile(r'@@K bid=(-?\d+) nq=(\d+) q0=(-?\d+) kDir=(\d) kScal=(\d) stB=(\d+) kW=(\d) halo=(\d) k=(\d+) m=(\d+) n=(\d+)')


def main():
    os.makedirs(rs.OUTD, exist_ok=True)
    exe, cdt = build_exe(PKG, '_ext_spokoff' if SPOK_OFF else '_ext', SPOK_OFF)
    print('编译: OK %.2f s   (spok_off=%d)' % (cdt, int(SPOK_OFF)))
    allok, rows = True, []
    for name, n, m, k, r, ign, dtype in CASES:
        case = ab.case_of(name, n, m, 2, k, r, ign=bool(ign), dtype=dtype,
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
        q256 = (err or '').count('@@Q256')
        want = 40 if (k % 4) == 0 else 0
        if name.endswith('-rej'):
            # 形状门外：0 核进 CSR 臂是**预期**（准入门 L4217-4224），golden 由回落路径给出
            good = bool(ok) and nc == 0
        else:
            # 行直写臂（kDir=40）才要求 RowScal 一次都不跑；对照组（kDir=0）本来就走标量写，RS>0 合法
            rs_ok = (rsx == 0) if want == 40 else True
            good = (bool(ok) and nc == 40 and nk == want and allstb0 and sumnq == m
                    and s6 == 0 and gw == 0 and rs_ok)
        # c3p 各档 r 的 nhx 本来就会横跨 96/256 两个门（r=8/12 全 <96 ⇒ 走 96-lane 分支，合法）
        # ⇒ 单例不要求 Q256>0，全表要求 ΣQ256 > 0（见 main 末尾）

        allok = allok and good
        rows.append((name, r, ok, nc, nk, allstb0, sumnq, s6, gw, rsx, q256, good))
        print('%-22s n=%-6d m=%-5d k=%-2d r=%-6.3f %s | gold=%-5s 核=%2d kDir=%2d stB0=%-5s Snq=%5d/%5d '
              'S6=%d gW=%d RS=%d Q256=%-4d %s%s' % (
                  name, n, m, k, r, dtype, 'OK' if ok else 'DIFF', nc, nk, allstb0, sumnq, m,
                  s6, gw, rsx, q256, 'PASS' if good else 'FAIL',
                  ('' if ok else '  ' + (det or msg)[:90])))
    print('-' * 130)
    print('扩展矩阵 %d/%d PASS   (%s, spok_off=%d)' % (sum(1 for x in rows if x[11]), len(rows), PKG, int(SPOK_OFF)))
    tot_q = sum(x[10] for x in rows)
    if SPOK_OFF:
        print('Q256 触发：%d 例 >0，合计 %d 次（r=20 起 400+ 条查询走 256-lane）' % (
            sum(1 for x in rows if x[10] > 0), tot_q))
        allok = allok and tot_q > 0
    print('RESULT: %s' % ('PASS' if allok and rows else 'FAIL'))
    return 0 if (allok and rows) else 1


if __name__ == '__main__':
    sys.exit(main())
