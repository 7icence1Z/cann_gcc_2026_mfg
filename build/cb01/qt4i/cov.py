# -*- coding: utf-8 -*-
"""
build/cb01/qt4i/cov.py —— `v1370-us4qt`（查询向量化 QT，T=4）的**判题形状 + 判题拓扑**覆盖跑。

为什么必须另建（AGENTS.md §9 红线 ⑳ + §0.4 的 rowvec / v1290 前科）：
  常设门禁 `_suite_vec`(29 例, 全 `bn=1`) / `_suite_cells` / `_suite_seg` / `_golden_cmp` 对
  「依赖**每核查询数** / 核数」的新分支**零覆盖**；`v1032_pc.py` 虽 `bn=40`，但 8 个用例全走 cells 臂，
  根本不进 `RadiusGridScan`。本包改的正是 `RadiusGridScan` 的内层 ⇒ 必须自造 `bn=20`（µs 四格判题拓扑）
  的 fixture，并**报插桩执行计数**（只报"六门全绿"不合格）。

本脚本做四件事：
  1. **A/B 逐字节对拍**：A = 父包 `v940-c2vec`（`RadiusGridScan` 原样） vs B = 本包；bn=20（+ 少数 bn=1）。
  2. **`T'≡1` 对照列**（C 列）：**同一份源码**加 `-DQT4I_TMAX=1` ⇒ 打包闸恒假（`qtT < 2`）。
     C 与 A 逐字节相同 ⇒ 新增的代码在"不打包"时是零影响的；B 与 C 不同 ⇒ 差异只可能来自打包路径。
  3. **插桩读数**（P/Q 列）：本包自带 `QT4I_INSTR` 钩子（默认 0 = 真机构建零代码零符号），
     本地 TU 里 `#define QT4I_INSTR 1` 后由驱动 `main` 前的静态对象装表并落盘：
       `T'` 直方图 / 打包组数 / `Σnq` / 块访问数 / 残段污染 lane 数 / `ΣT'`。
  4. **闸强度压力**（G 列）：`-DQT4I_TMAX=8`。容量三闸（`2028/al`、`NB/al`、`LV_MK/qtMSK`）应当自己
     把 `T'` 夹回安全值 ⇒ G 必须与 A 逐字节相同；若 G 变红，说明有一条闸没起作用。

覆盖的形状（`bn=20` = µs 四格判题拓扑；`bn=1` 只在需要"单核看全 75 条查询"时用）：
  c1    D3 fp32 m=75  n=448  k=32   ⇒ al=448  *T'=4*
  c7    D3 fp16 m=75  n=448  k=32   ⇒ al=448  *T'=4*
  c1b   D3 fp32 m=75  n=500  k=32   ⇒ al=512  *T'=3*（`al > nvu` ⇒ 残段投毒 lane 被真正检查）
  c8b   D2 fp16 m=75  n=448  k=32   ⇒ al=448  *T'=4*（D=2 打包：链上只有 1 个 `Add`，无 `c2` 项）
  d2k64 D2 fp32 m=75  n=448  k=64   ⇒ al=448  k>=64 ⇒ NB=2048 ⇒ *T'=4*；bn=1 时 `segGate` 为真 ⇒ 走分段支
  c2    D2 fp32 m=20  n=448  k=32 bx=2 bn=20 ⇒ 每核 1 条 ⇒ 预登记 `T'≡1`
  c8    D2 fp16 m=20  n=448  k=32 by=2 bn=20 ⇒ 每核 1 条 ⇒ 预登记 `T'≡1`
  z3/z5 D3 fp32 m=3/5 n=448 k=32     ⇒ 每核 1 条 ⇒ 预登记 `T'≡1`
  mb    D3 fp32 m=75  n=2496 k=32    ⇒ 块1 `al=2048`（`T'` 被价格律夹成 0 ⇒ 不打包）；
                                       块2 `al=448`，前两条查询已在块1 顶满 K ⇒ *T'=2*

用法：
  python -B build\\cb01\\qt4i\\cov.py [包名] [--only=c1,mb] [--break=specix|tshort] [--nocmp]
负对照 `--break=`（**只改本地副本，包内不动**）：
  specix 把打包取出用的 `GatherMask` 源换成规格书写的 `oIXB + t*al*4`（表只建到 `ntab = min(n,NB)`
         ⇒ 段 1..3 读未初始化 UB）⇒ 预期变红，证明"候选下标恒为 e"这条修正承重。
  tshort 把 `Add(d2P, d2P, ttP, tpAl)` 的长度打成 `al` ⇒ 只有段 0 被累加 ⇒ 预期变红。
"""
import importlib.util
import io
import os
import sys
import zlib

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')

argv = [a for a in sys.argv[1:] if not a.startswith('--')]
PKG = argv[0] if argv else 'v1370-us4qt'
PARENT = 'v940-c2vec'
BREAK = ''
ONLY = None
NOCMP = False
for a in sys.argv[1:]:
    if a.startswith('--break='):
        BREAK = a.split('=', 1)[1]
    elif a.startswith('--only='):
        ONLY = [t.strip() for t in a.split('=', 1)[1].split(',') if t.strip()]
    elif a == '--nocmp':
        NOCMP = True

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

OUTD = os.path.join(HERE, '_out')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

KP = os.path.join(ROOT, 'ops', 'radius', PARENT, 'op_kernel', 'radius.cpp')
KB = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')

# ---------------------------------------------------------------- 插桩（只在本地 TU 里存在）
#   放在 core **之前**：`#define QT4I_INSTR 1` 必须在包的 `#ifndef` 之前生效。
PROBE_PRE = r'''
// ===== [qt4i 插桩] 只在本地 hostsim TU 里存在；真机包内不含这些行 =====
#include <cstdio>
#include <cstdlib>
#define QT4I_INSTR 1
static long long g_q4Hist[8] = {0, 0, 0, 0, 0, 0, 0, 0};   // [0]=T' 直方图，索引 = T'
static long long g_q4V[8]    = {0, 0, 0, 0, 0, 0, 0, 0};
static void qt4i_hook(int id, long long v) {
    if (id == 0) { const int b = (v >= 0 && v < 8) ? (int)v : 7; ++g_q4Hist[b]; }
    else if (id >= 0 && id < 8) { g_q4V[id] += v; }
}
struct Qt4iDump {
    ~Qt4iDump() {
        fprintf(stderr,
                "Q4I h1=%lld h2=%lld h3=%lld h4=%lld grp=%lld nqsum=%lld blk=%lld pol=%lld pq=%lld\n",
                g_q4Hist[1], g_q4Hist[2], g_q4Hist[3], g_q4Hist[4],
                g_q4V[1], g_q4V[2], g_q4V[6], g_q4V[4], g_q4V[5]);
    }
};
static Qt4iDump g_qt4iDump;
'''

#   放在 core **之后**（`g_qt4iHook` 已声明）、drv 之前：静态初始化在 main 之前跑。
PROBE_POST = r'''
// ===== [qt4i 插桩] 装表（core 之后、main 之前）=====
static struct Qt4iInstall { Qt4iInstall() { g_qt4iHook = &qt4i_hook; } } g_qt4iInstall;
'''


def compose(kernel_path, tag, pre='', post='', flags=()):
    """照 us4pa/cov.py 的同款流程组 TU；`pre` 在 core 前、`post` 在 core 后。"""
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kernel_path)
    parts = [
        '// 自动生成，勿手改（build/cb01/qt4i/cov.py）  %s  %s' % (os.path.basename(kernel_path), tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        pre,
        core,
        post,
        drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    cmd = [ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe] + list(flags) + [tu]
    p = ab.subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tu)
    print('  编译 OK: %s %s' % (os.path.basename(exe), ' '.join(flags)))
    return exe


# ---------------------------------------------------------------- 负对照（只改本地副本）
def patch_break(text, mode):
    if mode == 'specix':
        old = ('                            GatherMask(sel, ix.ReinterpretCast<int32_t>(), '
               'mkt.ReinterpretCast<uint32_t>(),\n'
               '                                       true, nvu, {1, 1, 0, 0}, selv);')
        new = ('                            LocalTensor<uint32_t> ixs(TPosition::VECCALC,\n'
               '                                (uint32_t)(oIXB + (uint32_t)t * al * 4u), al);\n'
               '                            GatherMask(sel, ixs.ReinterpretCast<int32_t>(), '
               'mkt.ReinterpretCast<uint32_t>(),\n'
               '                                       true, nvu, {1, 1, 0, 0}, selv);')
    elif mode == 'tshort':
        old = 'Add(d2P, d2P, ttP, tpAl);'
        new = 'Add(d2P, d2P, ttP, al);'
    else:
        raise SystemExit('未知 --break=%s（可选 specix / tshort）' % mode)
    n = text.count(old)
    if n < 1:
        raise SystemExit('负对照锚点 %s 命中 %d 次' % (mode, n))
    print('  ⚠️ 负对照 %s 已生效（锚点命中 %d 次，只改本地副本）' % (mode, n))
    return text.replace(old, new)


# ---------------------------------------------------------------- 判题形状集
# (族名, n, m, D, k, dtype, bx, by, bns)
FAM = [
    ('c1',    448,  75, 3, 32, 'f32', 1, 1, (20,)),
    ('c7',    448,  75, 3, 32, 'f16', 1, 1, (20,)),
    ('c1b',   500,  75, 3, 32, 'f32', 1, 1, (20,)),
    ('c8b',   448,  75, 2, 32, 'f16', 1, 1, (20,)),
    ('d2k64', 448,  75, 2, 64, 'f32', 1, 1, (20, 1)),
    ('c6b',   256,  75, 2, 32, 'f32', 1, 1, (20,)),   # NB=512 类（c6 档）：al=256 ⇒ T'=2、LV_MK=96、qtMSK=32
    ('c2',    448,  20, 2, 32, 'f32', 2, 1, (20,)),
    ('c8',    448,  20, 2, 32, 'f16', 1, 2, (20,)),
    ('z3',    448,   3, 3, 32, 'f32', 1, 1, (20,)),
    ('z5',    448,   5, 3, 32, 'f32', 1, 1, (20,)),
    ('mb',   2496,  75, 3, 32, 'f32', 1, 1, (20, 1)),
]
RS = [0.0, 0.1, 0.126, 2.0]      # AGENTS §0.0：三密度 r ∈ {0.1, 0.126, 2.0}；0.0 是 r=0 契约边
IGNS = [False, True]
NB1 = 2048                       # 块2 的起点（mb 专用：D=3 ⇒ NB=2048）


def box_side(D, n, r, ht):
    if r <= 0.0 or ht <= 0.0:
        return 1.0
    if D == 2:
        return r * np.sqrt(np.pi * n / ht)
    return r * np.cbrt((4.0 / 3.0) * np.pi * n / ht)


def make_case(name, n, m, D, k, dt, bx, by, r, ht, L, ign, seed, mb=False):
    rng = np.random.default_rng(seed)
    if dt == 'f16':
        # 判题机 f16 用例要求坐标在 float16 里逐位可表示（radius_ref 拒绝有损用例）
        r = float(np.float16(r))
    if mb:
        gx = rng.uniform(-0.62, 0.62, size=(n, D)).astype(np.float32)
        gy = rng.uniform(-0.62, 0.62, size=(m, D)).astype(np.float32)
        gy[0, :] = 0.0          # 块1（[0,2048)）就顶满 K
        gy[1, :] = 0.0
        gy[2, :] = np.float32(1.0e4)   # 永远不命中 ⇒ 块2 里只剩它俩存活 ⇒ T'=2
        gy[3, :] = np.float32(1.0e4)
        ign = False            # mb 只跑 ign=False（自剔除由 c1/c7 的 ign=True 覆盖）
    else:
        gx = rng.uniform(-L / 2, L / 2, size=(n, D)).astype(np.float32)
        if dt == 'f16':
            gx = gx.astype(np.float16).astype(np.float32)
        if ign:
            gy = gx[:m].copy()          # 自重叠：查询点直接取 x 的前 m 个 ⇒ 必出 j == i
        else:
            gy = rng.uniform(-L / 2, L / 2, size=(m, D)).astype(np.float32)
            if dt == 'f16':
                gy = gy.astype(np.float16).astype(np.float32)
    px = [int(round(n * i / bx)) for i in range(bx + 1)] if bx > 1 else [0, n]
    py = [int(round(m * i / by)) for i in range(by + 1)] if by > 1 else [0, m]
    c = ab.REF._mk_case(gx, gy, r, k, px, py, ignore_same=ign, dtype=dt)
    return c


def q4i_of(err):
    d = {}
    for ln in (err or '').split('\n'):
        if ln.startswith('Q4I '):
            for it in ln[4:].split():
                k, v = it.split('=')
                d[k] = int(v)
    return d


def qfmt(d):
    if not d:
        return '  (no Q4I)'
    return ('  T1..4=%d/%d/%d/%d grp=%d pq=%d nq=%d blk=%d pol=%d'
            % (d['h1'], d['h2'], d['h3'], d['h4'], d['grp'], d['pq'], d['nqsum'], d['blk'], d['pol']))


def main():
    LOG = []

    def log(s=''):
        print(s)
        LOG.append(s)

    with io.open(KB, encoding='utf-8') as f:
        bt = f.read()
    if BREAK:
        bt = patch_break(bt, BREAK)
    KB_ROB = os.path.join(OUTD, '_kernel_%s.cpp' % ('brk_' + BREAK if BREAK else 'child'))
    with io.open(KB_ROB, 'w', encoding='utf-8', newline='\n') as f:
        f.write(bt)

    log('== qt4i 覆盖 · A=%s / B=%s%s   bn ∈ 判题拓扑'
        % (PARENT, PKG, (' [负对照 %s]' % BREAK) if BREAK else ''))
    exA = compose(KP, 'A')
    exB = compose(KB_ROB, 'B')
    exC = compose(KB_ROB, 'C', flags=('-DQT4I_TMAX=1',))
    exG = compose(KB_ROB, 'G', flags=('-DQT4I_TMAX=8',))
    exP = compose(KB_ROB, 'P', pre=PROBE_PRE, post=PROBE_POST)
    exQ = compose(KB_ROB, 'Q', pre=PROBE_PRE, post=PROBE_POST, flags=('-DQT4I_TMAX=1',))

    rows = []
    for (fam, n, m, D, k, dt, bx, by, bns) in FAM:
        if ONLY and fam not in ONLY:
            continue
        for bn in bns:
            log('--- %s  n=%d m=%d D=%d k=%d %s bx=%d by=%d  bn=%d ---'
                % (fam, n, m, D, k, dt, bx, by, bn))
            log('  %-6s %-4s %-4s | %-9s %-9s %-9s | %s'
                % ('dens', 'r', 'ign', 'A==B', 'A==C', 'A==G', 'P: 插桩读数'))
            for ign in IGNS:
                for r in RS:
                    if fam == 'mb' and ign:
                        continue
                    if fam == 'mb':
                        L, ht = 1.0, 0.0
                        rr = 1.5
                    else:
                        ht = (0.0 if r == 0.0 else (0.90 * n if r > 1.0 else 0.15 * n))
                        L = box_side(D, n, r, ht)
                        rr = r
                    name = '%s|r%s|i%d|bn%d' % (fam, r, 1 if ign else 0, bn)
                    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
                    c = make_case(name, n, m, D, k, dt, bx, by, rr, ht, L, ign, seed, mb=(fam == 'mb'))
                    tag = (zlib.crc32(name.encode('utf-8')) & 0xFFFFFF)
                    oA = os.path.join(OUTD, '%s.%d.A.txt' % (tag, bn))
                    oB = os.path.join(OUTD, '%s.%d.B.txt' % (tag, bn))
                    rA, eA = ab.run(exA, c, oA, bn)
                    rB, eB = ab.run(exB, c, oB, bn)
                    ab_ = ab.cmp_bytes(rA, rB)
                    ac = ag = 'skip'
                    if not NOCMP:
                        rC, _ = ab.run(exC, c, oB + '.C', bn)
                        ac = ab.cmp_bytes(rA, rC)
                        rG, _ = ab.run(exG, c, oB + '.G', bn)
                        ag = ab.cmp_bytes(rA, rG)
                    rP, eP = ab.run(exP, c, oB + '.P', bn)
                    dP = q4i_of(eP)
                    rQ, eQ = ab.run(exQ, c, oB + '.Q', bn)
                    dQ = q4i_of(eQ)
                    log('  %-6s %-4s %-4s | %-9s %-9s %-9s | %s'
                        % ('r%s' % r, rr, int(ign), ab_, ac, ag, qfmt(dP).strip()))
                    if dQ:
                        log('  %-6s %-4s %-4s | %-9s %-9s %-9s | %s'
                            % ('', '', '', '', '', 'TMAX=1:', qfmt(dQ).strip()))
                    rows.append((fam, bn, ign, r, ab_, ac, ag, dP, dQ))

    # ---- 汇总：预登记判据的自检 ----
    log('')
    log('== 汇总 ==')
    bad = [x for x in rows if x[4] != 'OK']
    log('  A==B 不等的格子数 = %d / %d' % (len(bad), len(rows)))
    for x in bad:
        log('    ✗ %s bn=%d ign=%d r=%s ⇒ %s' % (x[0], x[1], x[2], x[3], x[4]))
    for j, lab in ((5, 'A==C(TMAX=1)'), (6, 'A==G(TMAX=8)')):
        bad2 = [x for x in rows if x[j] not in ('OK', 'skip')]
        log('  %s 不等的格子数 = %d / %d' % (lab, len(bad2), len(rows)))
        for x in bad2:
            log('    ✗ %s bn=%d ign=%d r=%s ⇒ %s' % (x[0], x[1], x[2], x[3], x[j]))
    grp = sum(x[7].get('grp', 0) for x in rows if x[7])
    log('  Σ(打包组数) over 全部格子 = %d' % grp)
    h = {}
    for x in rows:
        for kk_ in ('h1', 'h2', 'h3', 'h4'):
            h[kk_] = h.get(kk_, 0) + (x[7].get(kk_, 0) if x[7] else 0)
    log('  Σ(直方图) T1..4 = %d/%d/%d/%d' % (h.get('h1', 0), h.get('h2', 0), h.get('h3', 0), h.get('h4', 0)))
    pol = sum((x[7].get('pol', 0) if x[7] else 0) for x in rows)
    log('  Σ(残段污染 lane) = %d' % pol)
    # 预登记：c2/c8 必须 100% 回退（T'≡1）
    for fam in ('c2', 'c8', 'z3', 'z5'):
        sub = [x for x in rows if x[0] == fam and x[7]]
        g = sum(x[7]['grp'] for x in sub)
        t4 = sum(x[7]['h4'] + x[7]['h3'] + x[7]['h2'] for x in sub)
        log('  预登记② %-3s : 组数=%d（应为 0）  打包查询(>=2)=%d（应为 0）  nq=%d'
            % (fam, g, t4, sum(x[7]['nqsum'] for x in sub)))
    for fam in ('c1', 'c7', 'c8b', 'd2k64', 'c1b', 'c6b', 'mb'):
        sub = [x for x in rows if x[0] == fam and x[7]]
        if not sub:
            continue
        g = sum(x[7]['grp'] for x in sub)
        log('  预登记① %-5s: 组数=%d  T1..4=%d/%d/%d/%d  pol=%d'
            % (fam, g, sum(x[7]['h1'] for x in sub), sum(x[7]['h2'] for x in sub),
               sum(x[7]['h3'] for x in sub), sum(x[7]['h4'] for x in sub),
               sum(x[7]['pol'] for x in sub)))

    out = os.path.join(OUTD, 'REPORT%s.txt' % (('_brk_' + BREAK) if BREAK else ''))
    with io.open(out, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(LOG) + '\n')
    print('\n报告已写: %s' % out)


if __name__ == '__main__':
    main()
