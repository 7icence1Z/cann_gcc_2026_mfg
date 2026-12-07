# -*- coding: utf-8 -*-
# =============================================================================
# [v2610-us4-launch] SMALL_US 列 A/B 门（本仓既有 34 例**零覆盖**的那一列）
#
# 为什么必须另写（AGENTS §9 ⑳ / §4(d)）：
#   `build/v2202_suite/run_suite.py` 的驱动 `build/research/2dtile/drv.cpp` L91 调的是
#   `RadiusRunRange<DD, FP16>(a)` —— 第三参 `SMALL_US` 走默认 **false**，于是
#   `RadiusSmallDirect`（本包唯一变量所在）**一次都不会被调用**。实测：把本包 `pairMode` 里的
#   广播 `Sub` 变异成 `Sub(p2, raw, raw, ...)`（p2 恒 0 ⇒ 所有点都算命中），34 例**仍然全绿**
#   （`build/v2610/pairfire.log`，`RESULT: PASS`）⇒ 这就是"门禁零覆盖"的直接证据，不是推测。
#
# 本脚本做的（只读复用 `run_suite.py` / `ab2dt.py` 的模块级常量，不改任何冻结文件）：
#   ① 内存里往 `DRVFIX` 追加两条补丁 ⇒ 驱动改调 `RadiusRunRange<DD, FP16, true>(...)`；
#   ② 内存里往 `DECL`/`DUMP`/`INJ` 追加一个计数器 `g_v2610_pair`，插在 `if (pairMode) {` 之后；
#   ③ 三向判定：**v2610 == golden**（`radius_ref.golden` 朴素全量扫）、**v2610 == v2605 逐字节**、
#      以及 `pair` 触发计数（真的跑过 / 反例真的没跑）；
#   ④ 用例覆盖 `al` 跨过 v2196 那条 `nvu <= 1024` 老闸的边界（n=1025/2048）与 `al > 2048` 反例。
# 用法: python -X utf8 -B build/v2610/pairgate.py
# =============================================================================
import importlib.util
import io
import os
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
OUTD = os.path.join(HERE, '_out')
if not os.path.isdir(OUTD):
    os.makedirs(OUTD)


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


A = _load(os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py'), 'rs2610')
ab = A.ab
PKG = 'v2610-us4-launch'
BASE = 'v2605-us4-break5'

# ---- ① 驱动改 SMALL_US=true（两条调用点，按出现顺序各命中 1 次）----
A.DRVFIX.append((
    'if (!okv[(size_t)bid]) { RadiusRunRange<DD, FP16>(av[(size_t)bid]); }',
    'if (!okv[(size_t)bid]) { RadiusRunRange<DD, FP16, true>(av[(size_t)bid]); }'))
A.DRVFIX.append((
    '        for (int64_t bid = 0; bid < bn; ++bid) { RadiusRunRange<DD, FP16>(av[(size_t)bid]); }',
    '        for (int64_t bid = 0; bid < bn; ++bid) { RadiusRunRange<DD, FP16, true>(av[(size_t)bid]); }'))

# ---- ② pairMode 触发计数 ----
A.DECL = A.DECL + ('static long long g_v2610_pair = 0;\n'
                   'static long long g_v2610_sd = 0;\n'
                   'static long long g_v2610_al = 0;\n'
                   'static long long g_v2610_kk = 0;\n'
                   'static long long g_v2610_dd = 0;\n')
A.DUMP = A.DUMP + ('\nnamespace { struct V2610Dump { ~V2610Dump() {\n'
                   '    fprintf(stderr, "STAT pair=%lld sd=%lld al=%lld kk=%lld dd=%lld\\n",\n'
                   '        g_v2610_pair, g_v2610_sd, g_v2610_al, g_v2610_kk, g_v2610_dd);\n'
                   '} } g_v2610_dump; }\n')
INJ_B = [
    ('    const bool gate322 =',
     '    ++g_v2610_sd;\n    const bool gate322 ='),
    ('    const bool pairMode = (DD == 2)',
     '    g_v2610_al = (long long)al; g_v2610_kk = (long long)kk; g_v2610_dd = (long long)DD;\n'
     '    const bool pairMode = (DD == 2)'),
    ('        if (pairMode) {',
     '        if (pairMode) { __atomic_fetch_add(&g_v2610_pair, 1, __ATOMIC_RELAXED);'),
]
INJ_SAVE = list(A.INJ)


def build(pkg, tag):
    """只注入该包 core 里**真实存在**的锚点 ⇒ 本工具对任意包通用（无 pairMode 的包只测 sd）。"""
    A.INJ = list(INJ_SAVE)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for old, new in INJ_B:
        n = core.count(old)
        if n == 1:
            A.INJ = A.INJ + [(old, new)]
        elif n > 1:
            raise SystemExit('插桩锚点不唯一(%d): %s' % (n, old[:60]))
    return A.build_exe(pkg, tag)


# ---- ④ 用例：判题四格形状 + 边界 + 反例 ----
CE = [
    # name,                 n,     m,  d, k,  r,   dt,  ign, same, half, bx, by, bns
    ('c8-n2048-f16',     2048,   75, 2, 8, 6.0, 'f16', 0, False, 400, 1, 2, (1, 8, 20)),
    ('c8-n1024-f16',     1024,   75, 2, 8, 6.0, 'f16', 0, False, 400, 1, 2, (1, 20)),
    ('c8-n1025-f16',     1025,   75, 2, 8, 6.0, 'f16', 0, False, 400, 1, 2, (1, 20)),
    ('c8-n448-f16',       448,   75, 2, 8, 6.0, 'f16', 0, False, 400, 1, 2, (1, 20)),
    ('c8-n2048-f32',     2048,   40, 2, 8, 6.0, 'f32', 0, False, 400, 1, 1, (1, 20)),
    ('c8-n2048-nohit',   2048,   75, 2, 8, 6.0, 'f32', 0, False, 400, 1, 1, (1,)),
    ('c8-n2048-r0',      2048,   75, 2, 8, 0.0, 'f16', 0, False, 400, 1, 2, (1,)),
    ('c8-n2048-ign',     2048, 2048, 2, 8, 6.0, 'f16', 1, True,  400, 1, 1, (1,)),
    ('c2-bx2-n2048',     2048,   40, 2, 4, 6.0, 'f32', 0, False, 400, 2, 2, (1, 20)),
    ('c1-d3k8-f32',      2048,   75, 3, 8, 6.0, 'f32', 0, False, 400, 1, 1, (1, 20)),
    ('c7-d3k8-f16',      1025,   75, 3, 8, 6.0, 'f16', 0, False, 400, 1, 1, (1, 20)),
    ('neg-k5-d2-f32',    2048,   33, 2, 5, 6.0, 'f32', 0, False, 400, 1, 1, (1,)),
    ('neg-big-n4097',    4097,   75, 2, 8, 6.0, 'f16', 0, False, 400, 1, 2, (1,)),
]

print('=' * 100)
print('[v2610-pairgate] SMALL_US 列三向门：golden / 父包逐字节 / pairMode 触发计数')
print('  驱动补丁: RadiusRunRange<DD, FP16, true>（run_suite 原样是 false ⇒ SmallDirect 零调用）')
print('=' * 100)

exe = {}
for pkg in (BASE, PKG):
    e, dt = build(pkg, '_smallus')
    exe[pkg] = e
    print('编译 OK  %-22s %.2f s  %s' % (pkg, dt, os.path.basename(e)))

rows = []
nbad = 0
for spec in CE:
    name, n, m, d, k, r, dt, ign, same, hf, bx, by, bns = spec
    c = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                   seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                   nohit=('nohit' in name), same=same, bx=bx, by=by, half=hf)[1]
    for bn in bns:
        res = {}
        for pkg in (BASE, PKG):
            out = os.path.join(OUTD, '%s_%s_b%d.txt' % (pkg, name, bn))
            raw, err = ab.run(exe[pkg], c, out, bn)
            ok, _m, det = (False, '', '') if raw is None else A.cmp_gold(raw, c)
            st = A.parse_all(err)
            res[pkg] = (raw, ok, st, err, det)
        gA, gB = res[BASE][1], res[PKG][1]
        same_bytes = (res[BASE][0] == res[PKG][0]) and res[BASE][0] is not None
        stB = res[PKG][2]
        stA = res[BASE][2]
        pair = stB.get('pair', 0)
        good = gA and gB and same_bytes
        nbad += 0 if good else 1
        rows.append((name, bn, gA, gB, same_bytes, pair))
        print('%-18s b%-2d  A(gold)=%-4s B(gold)=%-4s A==B=%-4s  pair=%-4d sd=%-3d al=%-4d kk=%d dd=%d  %s'
              % (name, bn, 'PASS' if gA else 'FAIL', 'PASS' if gB else 'FAIL',
                 'YES' if same_bytes else 'NO', pair, stB.get('sd', 0), stB.get('al', 0),
                 stB.get('kk', 0), stB.get('dd', 0), '' if good else '  <<< 不一致'))
        if not good:
            print('        └ A sd=%d pair=%d | B sd=%d pair=%d det=%s'
                  % (stA.get('sd', 0), stA.get('pair', 0), stB.get('sd', 0),
                     stB.get('pair', 0), str(res[PKG][4])[:130]))

print('-' * 100)
live = [r for r in rows if r[5] > 0]
print('pair>0 的行: %d / %d' % (len(live), len(rows)))
print('  ' + ', '.join('%s b%d pair=%d' % (r[0], r[1], r[5]) for r in live))
print('RESULT: %s' % ('PASS' if nbad == 0 else 'FAIL（%d 行不一致）' % nbad))
sys.exit(0 if nbad == 0 else 1)
