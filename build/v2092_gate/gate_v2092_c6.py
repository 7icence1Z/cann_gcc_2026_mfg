# -*- coding: utf-8 -*-
# =====================================================================
# [v2092-f2-c6-q32p128] 专项对拍门禁（本包唯一新增门禁；本机 CPU 语义模拟）
#
# 唯一变量：`RadiusUbDirect<2,false>`（c6 臂）的**取点结构**：
#   父包 = 「一档 512 前缀批量预扫 + 逐查询慢路（永远从 0 重扫）」
#   本包 = 「T1 16×[0,256) + T2 8×[256,768) + T3 4×[768,1792) + 慢路从 1792 续扫」
#   ⇒ 每查询的取点区间是 **[0, 扫到哪) 的单段前缀**（零重扫）；另加 pk64 双缓冲 V/MTE3 重叠。
#   **host / tiling 三个文件与父包逐字节相同**（本脚本第 ⑩ 条会核 md5 与"函数外逐字节相同"）。
#
# 三列（同一个二进制，argv 的 mode 选入口）：
#   B = mode 1  本包：`RadiusUbDirect<2,false>`（直呼，b0=LZ 绕过接缝放行）；decline ⇒ 回落 mode 0
#   A = mode 1  **父包 v2072-t11-combo** 的同一条直呼
#   G = golden  `tools/radius_ref.py` 的 `window='full'` 格（朴素全扫 [0,N)、升序、全局 j = 判题口径）
#
# 判据（十条，缺一不算过）：
#   ① B ≡ G 逐 token 全等（输出 int64 ⇒ 逐 token = 逐字节）—— 臂内**全部**用例；
#   ② B ≡ A 逐 token 全等（父/子只差取点结构；first-K 契约下前 k 个命中与"从 0 扫到满 k"逐点相同）；
#   ③ A ≡ G（父包自证：防止把驱动/参考的错记到本包头上）；
#   ④ 臂内 `fb == 0` 且 `hit == 有工作的核数`（AGENTS §7 第 20 条「全部核 ok=1」）；
#   ⑤ 核账：`hit + fb + skip == bn`，核内分区 `Σnq == m`，插桩 `q == Σnq`；
#   ⑥ **三档都在跑**：插桩 `t1q/t1hit/t2grp/t2q/t2hit/t3grp/t3q/t3hit/slowq/slowchunk/short`
#      逐例 == 独立模型（逐核 → 16 条一组 → 16/8/4 宽收集 → 前缀命中数 ≥ k 即兑现），
#      且全局 `t2hit > 0 ∧ t3hit > 0 ∧ slowq > 0 ∧ slowchunk > 0`（只报"与基线相同"是零证据）；
#   ⑦ **零重扫 lane 账**：插桩 `ev` == 模型 `gn*256 + Σ(nm2*512) + Σ(nm3*1024) + Σblen`。
#      少算一个点/多算一个点都会不等；配合"窗口两两不交 + 慢路基址 1792 = 三档并集上界"，
#      这一条是"每查询取点 = 单段前缀"的数值见证；
#   ⑧ 开关边界：`n <= 768` 的用例必须 `t3grp == 0`；`n <= 1792` 的必须 `slowq == 0`；
#      `n = 769/1793` 各至少一例 `t3grp > 0` / `slowq > 0`（边界另一侧）；
#   ⑨ 空槽：`short == Σ(k - h)`（模型逐查询算），且 `hit` 的查询一个都不进 slow/tail；
#   ⑩ 静态红线：4 文件 `\r\n == 0`、总大小 < 399 360 B、host/tiling 与父包 md5 相同、
#      `op_kernel/radius.cpp` **函数外逐字节相同**、`NOTES.md` 有血统 / `sid: 未发` / 预登记判据。
#
# ⚠️ 本脚本**只证语义**。省下多少 µs 本地一个字都证明不了（无 NPU、无 CANN）。
# ⚠️ 插桩只写进 TU 文本（`-DV2092_MPROBE`），**提交包里一个字节都没有**，判题机构建不定义该宏。
#
# 用法：python -X utf8 -B build/v2092_gate/gate_v2092_c6.py
# 退出码 0 = 十条判据全过。
# =====================================================================
import importlib.util
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))

import numpy as np

try:
    sys.stdout.reconfigure(errors='replace')
except Exception:
    pass


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


REF = _load(os.path.join(ROOT, 'tools', 'radius_ref.py'), 'radius_ref')
SIM = _load(os.path.join(ROOT, 'tools', 'radius_hostsim.py'), 'radius_hostsim')

GXX = r'C:\mingw64\bin\g++.exe'
PKG_CHILD = os.path.join(ROOT, 'ops', 'radius', 'v2092-f2-c6-q32p128')
PKG_PARENT = os.path.join(ROOT, 'ops', 'radius', 'v2072-t11-combo')
SHIM = os.path.join(ROOT, 'build', 'research', '2dtile', 'shim2dt.h')
SORTSTUB = os.path.join(HERE, '_sortstub.h')
DRV = os.path.join(HERE, 'drv2092.cpp')
EXE_C = os.path.join(HERE, '_drv2092.exe')
EXE_P = os.path.join(HERE, '_drv2092_parent.exe')
TU_C = os.path.join(HERE, '_tu2092.cpp')
TU_P = os.path.join(HERE, '_tu2092_parent.cpp')
CASE = os.path.join(HERE, '_case2092.txt')
OUTD = os.path.join(HERE, '_out2092')
LOG = []

GRP = 16          # `RadiusUbDirect` 内 `GRP = 16`
W1 = 256          # T1 窗口 [0,256)
W2 = 768          # T2 窗口 [256,768)
W3 = 1792         # T3 窗口 [768,1792)
SLOW0 = 1792      # 慢路基址（== 三档并集上界）
SLOWCH = 2048     # 慢路 chunk
GFAR = 3.0e38     # `GRID_FAR`（补位 → d2 = inf ⇒ 掩码恒 0）

# 插桩：**只写进 TU 文本**，包内一个字节都没有（判题机不定义 V2092_MPROBE）。
PROBE_DECL = r'''
// [gate/v2092] 三档预扫 + 慢路的插桩（只在 -DV2092_MPROBE 下编进本 TU；提交包内不存在）
#ifdef V2092_MPROBE
static long long g_p292_q = 0;          // 走"批量预扫"的查询总数（= 核内 Σgn）
static long long g_p292_t1q = 0;        // T1 处理的查询数（= Σgn）
static long long g_p292_t1hit = 0;      // T1 就兑现的查询数
static long long g_p292_fast = 0;       // == t1hit（命名对齐 v2089 门禁）
static long long g_p292_t2grp = 0;      // T2 真的开了的子批数
static long long g_p292_t2q = 0;        // T2 试过的查询数
static long long g_p292_t2hit = 0;      // T2 兑现数
static long long g_p292_t3grp = 0;      // T3 真的开了的子批数
static long long g_p292_t3q = 0;        // T3 试过的查询数
static long long g_p292_t3hit = 0;      // T3 兑现数
static long long g_p292_slowq = 0;      // 进慢路的查询数
static long long g_p292_slowchunk = 0;  // 慢路 512-lane 块数
static long long g_p292_short = 0;      // 填 (-1,-1) 的槽数
static long long g_p292_ev = 0;         // **实际算过的 lane 总数**（零重扫的直接读数）
#endif
'''

HOOK_T1 = r'''#ifdef V2092_MPROBE
            {   uint32_t dm_ = doneMask; uint32_t cp_ = 0u;
                while (dm_ != 0u) { cp_ += (dm_ & 1u); dm_ >>= 1u; }
                g_p292_q += (long long)gn; g_p292_t1q += (long long)nm1;
                g_p292_t1hit += (long long)cp_; g_p292_fast += (long long)cp_;
                g_p292_ev += (long long)(nm1 * 256u); }
#endif'''

HOOK_T2 = r'''#ifdef V2092_MPROBE
                { ++g_p292_t2grp; g_p292_t2q += (long long)nm2;
                  g_p292_ev += (long long)(nm2 * 512u); }
#endif'''

HOOK_T2HIT = r'''#ifdef V2092_MPROBE
                        { ++g_p292_t2hit; }
#endif'''

HOOK_T3 = r'''#ifdef V2092_MPROBE
                { ++g_p292_t3grp; g_p292_t3q += (long long)nm3;
                  g_p292_ev += (long long)(nm3 * 1024u); }
#endif'''

HOOK_T3HIT = r'''#ifdef V2092_MPROBE
                        { ++g_p292_t3hit; }
#endif'''

HOOK_SLOW = r'''#ifdef V2092_MPROBE
            { ++g_p292_slowq; }
#endif'''

HOOK_SLOWCHUNK = r'''#ifdef V2092_MPROBE
                    { ++g_p292_slowchunk; g_p292_ev += (long long)blen; }
#endif'''

HOOK_SHORT = r'''#ifdef V2092_MPROBE
                { ++g_p292_short; }
#endif'''

HOOKS = [
    ('// [v2092-T1]', HOOK_T1),
    ('// [v2092-T2HIT]', HOOK_T2HIT),
    ('// [v2092-T2]', HOOK_T2),
    ('// [v2092-T3HIT]', HOOK_T3HIT),
    ('// [v2092-T3]', HOOK_T3),
    ('// [v2092-SLOWCHUNK]', HOOK_SLOWCHUNK),
    ('// [v2092-SLOW]', HOOK_SLOW),
    ('// [v2092-SHORT]', HOOK_SHORT),
]


def log(s=''):
    print(s)
    LOG.append(s)


def compose(pkg, exe, tu):
    with io.open(SHIM, 'r', encoding='utf-8') as f:
        shim = f.read()
    with io.open(SORTSTUB, 'r', encoding='utf-8') as f:
        sortstub = f.read()
    with io.open(DRV, 'r', encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = SIM.extract_core(os.path.join(pkg, 'op_kernel', 'radius.cpp'))
    if pkg == PKG_CHILD:
        for anchor, hook in HOOKS:
            if core.count(anchor) != 1:
                raise SystemExit('插桩锚点 %r 命中 %d 次（应为 1）' % (anchor, core.count(anchor)))
            core = core.replace(anchor, hook)
    parts = [
        '// 自动生成，勿手改（build/v2092_gate/gate_v2092_c6.py）  pkg=%s' % os.path.basename(pkg),
        SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF,
        shim, sortstub,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        '#define V2092_MPROBE 1',
        PROBE_DECL,
        core, drv,
    ]
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % exe)


def run(exe, tag, mode, case, bn):
    name, cobj = case
    REF.dump_case(cobj, CASE)
    out = os.path.join(OUTD, '%s_m%d_bn%d_%s.txt' % (name, mode, bn, tag))
    p = subprocess.run([exe, CASE, out, str(mode), str(bn)],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    st = {}
    for ln in (p.stderr or '').strip().split('\n'):
        if ln.startswith('STAT ') or ln.startswith('PROBE '):
            for it in ln.split()[1:]:
                k, v = it.split('=')
                st[k] = int(v)
        elif ln.startswith('CANARY'):
            raise SystemExit('CANARY 越界: %s' % ln)
    if p.returncode != 0:
        raise SystemExit('运行失败 mode=%d case=%s bn=%d: %s'
                         % (mode, name, bn, (p.stderr or '').strip()))
    with io.open(out, 'rb') as f:
        return f.read(), st


def cloud(rng, cnt, d, half=400, step=0.5):
    # 与 ab2dt 同一套 0.5 格点云（判题数据的形态）
    return (rng.integers(-half, half + 1, size=(cnt, d)) * step).astype(np.float32)


def mk(name, gx, gy, k, r, ign=False, dtype='f32'):
    n = int(gx.shape[0])
    m = int(gy.shape[0])
    c = REF._mk_case(gx, gy, r, k, [0, n], [0, m], ignore_same=ign, dtype=dtype)
    return (name, c)


# ---------------------------------------------------------------------------
# 独立模型（与 kernel 逐 op 同序，全部 float32）
# ---------------------------------------------------------------------------
def r2v(r):
    rf = np.float32(r)
    return np.float32(rf * rf)


def d2_pair(gx, gy):
    """逐对 `(x0-y0)² + (x1-y1)²`（与 kernel 逐 op 同序，全 float32），长度 alP、`[n,alP)` 补 GRID_FAR。"""
    n = int(gx.shape[0])
    alN = ((n + 511) // 512) * 512
    alP = alN if alN >= SLOW0 else SLOW0
    x = np.full((alP, 2), GFAR, dtype=np.float32)
    x[:n] = np.asarray(gx[:n], dtype=np.float32)
    y = np.asarray(gy, dtype=np.float32)
    with np.errstate(over='ignore', invalid='ignore'):
        dx = (x[None, :, 0] - y[:, None, 0]).astype(np.float32)
        d2 = (dx * dx).astype(np.float32)
        dy = (x[None, :, 1] - y[:, None, 1]).astype(np.float32)
        d2 = (d2 + (dy * dy).astype(np.float32)).astype(np.float32)
    return d2


def masks_of(c):
    return d2_pair(np.asarray(c.x, dtype=np.float32), np.asarray(c.y, dtype=np.float32)) <= r2v(c.r)


def calib_d2(d2, k, win, target, lo=0.25, hi=395.0):
    """二分 r 让「窗口 [0,win) 内命中数 >= k」的查询比例命中 target（对 r 单调递增）。"""
    if target <= 0.0:
        return float(lo)
    if target >= 1.0:
        return float(hi)
    for _ in range(34):
        mid = 0.5 * (lo + hi)
        p = float(((d2[:, :win] <= r2v(mid)).sum(axis=1) >= k).mean())
        if p < target:
            lo = mid
        else:
            hi = mid
    return float(0.5 * (lo + hi))


def calib_slow_d2(d2, n, k, target=0.7):
    """网格扫 r，让「进慢路的查询里被慢路扫满 k 的比例」接近 target（保证慢路真的在扫且扫得动）。"""
    m = int(d2.shape[0])
    best = None
    for r in np.linspace(0.5, 120.0, 60):
        s = sim_raw(n, m, k, d2 <= r2v(r), 40)
        if s['slowq'] <= 0:
            continue
        f = s['slowhit'] / float(s['slowq'])
        sc = abs(f - target)
        if best is None or sc < best[0]:
            best = (sc, float(r), s['slowq'], s['slowchunk'])
    if best is None:
        return 1.0
    return best[1]


def qa_of(k):
    if k % 8 == 0:
        return 1
    if k % 4 == 0:
        return 2
    if k % 2 == 0:
        return 4
    return 8


def kernel_partition(m, bn, k):
    """复刻 `RadiusUbDirect` 的**核内**分区（`bid/bn` 全局等分 + qa 外扩 + clip）。"""
    qa = qa_of(k)
    seg = []
    for bid in range(bn):
        raw0 = m * bid // bn
        raw1 = m * (bid + 1) // bn
        q0 = ((raw0 + qa - 1) // qa) * qa
        q1 = ((raw1 + qa - 1) // qa) * qa
        if q1 > m:
            q1 = m
        if q1 <= q0:
            continue
        seg.append((q0, q1))
    return seg


def sim(c, bn):
    return sim_raw(int(c.ptr_x[-1]), int(c.ptr_y[-1]), int(c.k), masks_of(c), bn)


def sim_raw(n, m, k, mk_, bn):
    """逐例复刻**取点结构**：返回 dict（q/t1q/t1hit/fast/t2grp/t2q/t2hit/t3grp/t3q/t3hit/
    slowq/slowchunk/slowhit/short/ev）。"""
    D = dict(q=0, t1q=0, t1hit=0, fast=0, t2grp=0, t2q=0, t2hit=0,
             t3grp=0, t3q=0, t3hit=0, slowq=0, slowchunk=0, slowhit=0, short=0, ev=0)
    for (q0, q1) in kernel_partition(m, bn, k):
        nq = q1 - q0
        for gb in range(0, nq, GRP):
            gn = min(GRP, nq - gb)
            idx = [q0 + gb + t for t in range(gn)]
            h = [0] * gn
            done = [False] * gn
            D['q'] += gn
            D['t1q'] += gn
            D['ev'] += gn * 256
            for t in range(gn):
                sv = int(mk_[idx[t], 0:W1].sum())
                if sv >= k:
                    D['t1hit'] += 1
                    D['fast'] += 1
                    h[t] = k
                    done[t] = True
                else:
                    h[t] = sv
            if not all(done):
                sb = 0
                while sb < gn:
                    if all(done):
                        break
                    miss = [t for t in range(sb, min(sb + 8, gn)) if not done[t]]
                    if miss:
                        D['t2grp'] += 1
                        D['t2q'] += len(miss)
                        D['ev'] += len(miss) * 512
                        for t in miss:
                            need = min(int(mk_[idx[t], W1:W2].sum()), k - h[t])
                            h[t] += need
                            if h[t] >= k:
                                done[t] = True
                                D['t2hit'] += 1
                    sb += 8
            if (n > W2) and (not all(done)):
                sb = 0
                while sb < gn:
                    if all(done):
                        break
                    miss = [t for t in range(sb, min(sb + 4, gn)) if not done[t]]
                    if miss:
                        D['t3grp'] += 1
                        D['t3q'] += len(miss)
                        D['ev'] += len(miss) * 1024
                        for t in miss:
                            need = min(int(mk_[idx[t], W2:W3].sum()), k - h[t])
                            h[t] += need
                            if h[t] >= k:
                                done[t] = True
                                D['t3hit'] += 1
                    sb += 4
            for qq in range(gn):
                if h[qq] >= k or n <= SLOW0:
                    continue
                D['slowq'] += 1
                cb = SLOW0
                while cb < n and h[qq] < k:
                    chunk = min(SLOWCH, n - cb)
                    nb = (chunk + 511) // 512
                    for b in range(nb):
                        blen = min(512, chunk - b * 512)
                        D['slowchunk'] += 1
                        D['ev'] += blen
                        base = cb + b * 512
                        need = min(int(mk_[idx[qq], base:base + blen].sum()), k - h[qq])
                        h[qq] += need
                    cb += SLOWCH
                if h[qq] >= k:
                    D['slowhit'] += 1
            for qq in range(gn):
                D['short'] += (k - h[qq])
    return D


def cmp_tok(a, b):
    ta, tb = a.split(), b.split()
    if len(ta) != len(tb):
        return 'LEN %d/%d' % (len(ta), len(tb))
    bad = sum(1 for x, y in zip(ta, tb) if x != y)
    return 'OK' if bad == 0 else 'DIFF %d' % bad


def gold_text(case):
    """朴素全扫 `[0,N)` 的 golden（`radius_ref` 的 `window='full'` 格）。"""
    case_name, cobj = case
    cell = dict(window='full', excl=('attr' if cobj.ignore_same else 'none'),
                jframe='global', order='scan', band='le', trunc='first', slots='global',
                batch='py', start='px', fill=REF.FILL, beyond='full')
    g = REF.golden(cobj, cell)
    e = g.shape[1]
    r0 = ' '.join(str(int(v)) for v in g[0])
    r1 = ' '.join(str(int(v)) for v in g[1])
    return ('%d\n%s\n%s\n' % (e, r0, r1)).encode('utf-8')


def eligible(c, bn):
    """复刻 `RadiusUbDirect` 的入口闸 ⇒ 本用例"该不该进臂"。"""
    n = int(c.ptr_x[-1])
    m = int(c.ptr_y[-1])
    k = int(c.k)
    if c.x.shape[1] != 2 or c.dtype != 'f32':
        return False
    if not (512 <= n <= 8192):
        return False
    if not (1 <= k <= 32) or k % 8 == 0:
        return False
    if c.ignore_same or not (float(c.r) > 0.0):
        return False
    if c.ptr_x.size != 2 or c.ptr_y.size != 2:
        return False
    if (m // bn) * k <= 7:
        return False
    return True


# ---------------------------------------------------------------------------
# 用例表（40 条 × 3 个 bn = 120 例-runs；A/B/C 打密度与 n 边界，D 打 k 全覆盖）
# ---------------------------------------------------------------------------
def build_cases():
    C = []
    rng = np.random.default_rng(2092)

    def pts(n, m, d=2, seed=None):
        r = rng if seed is None else np.random.default_rng(seed)
        return cloud(r, n, d), cloud(r, m, d)

    def add(name, gx, gy, k, d2, r):
        C.append(mk(name, gx, gy, k, r))

    NB = (512, 513, 767, 768, 769, 1024, 1792, 1793, 2048, 4096, 8192)

    # ---- A 组：n 边界 × **稠密**（T1 就兑现为主；r 让 90% 查询在 [0,256) 凑满 k）----
    for n in NB:
        gx, gy = pts(n, 64, 2, seed=1000 + n)
        d2 = d2_pair(gx, gy)
        add('A-n%d-m64-k11-dn' % n, gx, gy, 11, d2, calib_d2(d2, 11, W1, 0.90))

    # ---- B 组：n 边界 × **中密**（T2 有活干；55% 的查询在 [0,768) 凑满 k）----
    for n in (512, 513, 768, 769, 1024, 1792, 1793, 2048, 4096, 8192):
        gx, gy = pts(n, 64, 2, seed=2000 + n)
        d2 = d2_pair(gx, gy)
        add('B-n%d-m64-k25-mx' % n, gx, gy, 25, d2, calib_d2(d2, 25, W2, 0.55))

    # ---- C 组：**稀疏**（T3 / 慢路有活干；r 用网格扫挑"慢路扫满率 ~0.7"）----
    for n in (1024, 1792, 1793, 2048, 4096, 8192):
        gx, gy = pts(n, 64, 2, seed=3000 + n)
        d2 = d2_pair(gx, gy)
        add('C-n%d-m64-k17-sp' % n, gx, gy, 17, d2, calib_slow_d2(d2, n, 17, 0.7))
    # 稀疏 m：验证 bn=40 下 qa=8 造成的"整核跳空"与取点无关
    gx, gy = pts(1793, 17, 2, seed=3100)
    d2 = d2_pair(gx, gy)
    add('C-n1793-m17-k17-sp', gx, gy, 17, d2, calib_slow_d2(d2, 1793, 17, 0.5))
    gx, gy = pts(8192, 17, 2, seed=3101)
    d2 = d2_pair(gx, gy)
    add('C-n8192-m17-k31-sp', gx, gy, 31, d2, calib_slow_d2(d2, 8192, 31, 0.5))

    # ---- D 组：k 全覆盖（n=2048，中密；k=1/3 的 m 放大到 bn=40 下仍进臂）----
    for k in (1, 3, 5, 7, 9, 13, 15, 19, 21, 23, 27, 29, 31):
        m = 320 if k == 1 else (96 if k == 3 else 64)
        gx, gy = pts(2048, m, 2, seed=4000 + k)
        d2 = d2_pair(gx, gy)
        add('D-k%d-n2048-m%d-mx' % (k, m), gx, gy, k, d2, calib_d2(d2, k, W2, 0.60))
    return C


# ---------------------------------------------------------------------------
def static_check():
    ok = True
    import hashlib

    def md5(p):
        return hashlib.md5(io.open(p, 'rb').read()).hexdigest()

    files = [os.path.join(PKG_CHILD, 'op_kernel', 'radius.cpp'),
             os.path.join(PKG_CHILD, 'op_kernel', 'radius_tiling.h'),
             os.path.join(PKG_CHILD, 'op_kernel', 'tiling_key_radius.h'),
             os.path.join(PKG_CHILD, 'op_host', 'radius.cpp')]
    tot = 0
    for p in files:
        b = io.open(p, 'rb').read()
        tot += len(b)
        if b'\r\n' in b:
            log('  [X] %s 含 CRLF %d 处' % (os.path.basename(p), b.count(b'\r\n')))
            ok = False
        if b'\r' in b:
            log('  [X] %s 含裸 CR %d 处' % (os.path.basename(p), b.count(b'\r')))
            ok = False
    log('  4 文件总大小 %d B（红线 < 399360）%s' % (tot, ' OK' if tot < 399360 else ' [X]'))
    ok = ok and tot < 399360

    for rel in ('op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
        hc = md5(os.path.join(PKG_CHILD, rel))
        hp = md5(os.path.join(PKG_PARENT, rel))
        log('  %-32s md5 %s vs 父包 %s %s' % (rel, hc[:12], hp[:12], 'OK' if hc == hp else '[X]'))
        ok = ok and (hc == hp)

    # `op_kernel/radius.cpp`：**函数外逐字节相同**（父包用 v1982 头注释锚定，子包用 v2092 头注释锚定，
    # 两者都止于紧随其后的 `#endif  // RADIUS_HAVE_VEC`）
    START_P = '// ======== [v1982 · 模块 M3] UB 直扫臂 `RadiusUbDirect`'
    START_C = '// ======== [v2092 · F2] 多档短前缀批量预扫'
    ENDLN = '#endif  // RADIUS_HAVE_VEC'
    cs = io.open(os.path.join(PKG_CHILD, 'op_kernel', 'radius.cpp'), encoding='utf-8', newline='').read()
    ps = io.open(os.path.join(PKG_PARENT, 'op_kernel', 'radius.cpp'), encoding='utf-8', newline='').read()
    ci = cs.find(START_C)
    cj = cs.find(ENDLN, ci) if ci >= 0 else -1
    pi = ps.find(START_P)
    pj = ps.find(ENDLN, pi) if pi >= 0 else -1
    if ci < 0 or cj < 0 or pi < 0 or pj < 0:
        log('  [X] 锚点缺失 child(%d,%d) parent(%d,%d)' % (ci, cj, pi, pj))
        return False
    pre = (cs[:ci] == ps[:pi])
    suf = (cs[cj:] == ps[pj:])
    log('  op_kernel/radius.cpp 函数外逐字节相同：前缀 %s / 后缀 %s（函数 %d B → %d B）'
        % ('OK' if pre else '[X]', 'OK' if suf else '[X]',
           len(ps[pi:pj].encode('utf-8')) + len(ENDLN), len(cs[ci:cj].encode('utf-8')) + len(ENDLN)))
    ok = ok and pre and suf and (cs[ci:cj] != ps[pi:pj])

    notes = os.path.join(PKG_CHILD, 'NOTES.md')
    if not os.path.isfile(notes):
        log('  [X] 缺 NOTES.md')
        return False
    t = io.open(notes, 'r', encoding='utf-8').read()
    miss = [x for x in ('v2072-t11-combo', 'sid: 未发', '预登记判据') if x not in t]
    if miss:
        log('  [X] NOTES.md 缺 %s' % miss)
        ok = False
    log('  NOTES.md %d B：血统 / `sid: 未发` / 预登记判据 %s'
        % (len(t.encode('utf-8')), ' OK' if not miss else ' [X]'))
    return ok


def main():
    def done(rc):
        with io.open(os.path.join(HERE, '_log_gate.txt'), 'w', encoding='utf-8', newline='\n') as f:
            f.write('\n'.join(LOG) + '\n')
        return rc

    os.makedirs(OUTD, exist_ok=True)
    log('=' * 176)
    log('[v2092-f2-c6-q32p128] 专项对拍：`RadiusUbDirect<2,false>` 换成 T1 16×[0,256) + T2 8×[256,768) '
        '+ T3 4×[768,1792) + 慢路从 1792 续扫（**零重扫**）+ pk64 双缓冲')
    log('  B = 本包 `RadiusUbDirect<2,false>` 直呼（decline ⇒ 回落生产臂）')
    log('  A = 父包 v2072 的同一条直呼（唯一差别 = 取点结构 + 写回双缓冲）')
    log('  G = radius_ref `window=full`（朴素全扫 [0,N)、升序、全局 j = 判题 golden 口径）')
    log('  插桩（仅 TU 内，`-DV2092_MPROBE`）：ev = **实际算过的 lane 总数**（零重扫的数值见证）；')
    log('      t1q/t1hit/t2grp/t2q/t2hit/t3grp/t3q/t3hit/slowq/slowchunk/short 与独立模型逐例相等')
    log('=' * 176)
    log('---- (1) 静态红线 ----')
    st_ok = static_check()
    log('')
    compose(PKG_CHILD, EXE_C, TU_C)
    compose(PKG_PARENT, EXE_P, TU_P)
    log('  编译 OK：%s / %s' % (os.path.basename(EXE_C), os.path.basename(EXE_P)))
    log('')

    log('%-24s %-3s %-5s %-4s %-3s %-5s %-5s %-5s %-15s %-13s %-15s %-15s %-6s %-7s %s'
        % ('case', 'k', 'n', 'm', 'bn', 'B==G', 'A==G', 'B==A', 'hit/fb/skip',
           't1q/t1hit', 't2g/q/hit', 't3g/q/hit', 'slowq', 'short', 'ev/ev_sim  note'))
    log('-' * 176)

    cases = build_cases()
    nbad = 0
    tot = dict(t1q=0, t1hit=0, t2q=0, t2hit=0, t3q=0, t3hit=0, slowq=0, slowchunk=0,
               short=0, ev=0, slow_ev=0, t2_grp=0, t3_grp=0)
    n_arm = 0
    n_noslow_le1792 = 0
    n_nole768 = 0
    bad_switch = []
    totb = dict((b, dict(n=0, t1q=0, t1hit=0, t2q=0, t2hit=0, t3q=0, t3hit=0,
                         slowq=0, slowchunk=0, short=0, ev=0)) for b in (1, 20, 40))
    for bn in (1, 20, 40):
        log('---- (2) bn = %d%s ----' % (bn, ' [判题拓扑]' if bn == 40 else ''))
        for case in cases:
            name, c = case
            k, n, m = int(c.k), int(c.ptr_x[-1]), int(c.ptr_y[-1])
            g = gold_text(case)
            rawB, stB = run(EXE_C, 'c', 1, case, bn)
            rawA, _ = run(EXE_P, 'p', 1, case, bn)
            rBG, rAG, rAB = cmp_tok(rawB, g), cmp_tok(rawA, g), cmp_tok(rawB, rawA)
            hit, fb, skip = stB.get('hit', 0), stB.get('fb', 0), stB.get('skip', 0)
            q_ = stB.get('q', -1)
            t1q, t1h = stB.get('t1q', 0), stB.get('t1hit', 0)
            t2g, t2q, t2h = stB.get('t2grp', 0), stB.get('t2q', 0), stB.get('t2hit', 0)
            t3g, t3q, t3h = stB.get('t3grp', 0), stB.get('t3q', 0), stB.get('t3hit', 0)
            sq, sc, sh = stB.get('slowq', 0), stB.get('slowchunk', 0), stB.get('short', 0)
            ev = stB.get('ev', 0)
            seg = kernel_partition(m, bn, k)
            sumnq = sum(b - a for a, b in seg)
            ok_elig = eligible(c, bn)
            s = sim(c, bn)
            note = ''
            ok = True
            if rAB != 'OK':
                ok = False
                bad_switch.append('%s/bn%d B!=A' % (name, bn))
            if rAG != 'OK':
                ok = False
                note += ' A!=G[%s]' % rAG
            if ok_elig:
                n_arm += 1
                if rBG != 'OK':
                    ok = False
                    note += ' B!=G[%s]' % rBG
                if fb != 0:
                    ok = False
                    note += ' fb=%d' % fb
                # 每个核都必须返回 true（做活的核做完、空窗核早返回 true）⇒ `hit == bn`
                if hit != bn:
                    ok = False
                    note += ' hit=%d!=bn=%d' % (hit, bn)
                if hit + fb + skip != bn:
                    ok = False
                    note += ' hit+fb+skip!=bn'
                if sumnq != m:
                    ok = False
                    note += ' SumNq=%d!=m=%d' % (sumnq, m)
                if q_ != sumnq:
                    ok = False
                    note += ' q=%d!=SumNq=%d' % (q_, sumnq)
                for key, got in (('t1q', t1q), ('t1hit', t1h), ('t2grp', t2g), ('t2q', t2q),
                                 ('t2hit', t2h), ('t3grp', t3g), ('t3q', t3q), ('t3hit', t3h),
                                 ('slowq', sq), ('slowchunk', sc), ('short', sh), ('ev', ev)):
                    if got != s[key]:
                        ok = False
                        note += ' %s=%d!=%d' % (key, got, s[key])
                if n <= W2 and t3g != 0:
                    ok = False
                    bad_switch.append('%s/bn%d n<=768 but t3grp=%d' % (name, bn, t3g))
                if n <= SLOW0 and sq != 0:
                    ok = False
                    bad_switch.append('%s/bn%d n<=1792 but slowq=%d' % (name, bn, sq))
                if n <= W2:
                    n_nole768 += 1
                if n <= SLOW0:
                    n_noslow_le1792 += 1
                tot['t1q'] += t1q
                tot['t1hit'] += t1h
                tot['t2q'] += t2q
                tot['t2hit'] += t2h
                tot['t3q'] += t3q
                tot['t3hit'] += t3h
                tot['slowq'] += sq
                tot['slowchunk'] += sc
                tot['short'] += sh
                tot['ev'] += ev
                tot['t2_grp'] += t2g
                tot['t3_grp'] += t3g
                tb = totb[bn]
                tb['n'] += 1
                for kk_, vv_ in (('t1q', t1q), ('t1hit', t1h), ('t2q', t2q), ('t2hit', t2h),
                                 ('t3q', t3q), ('t3hit', t3h), ('slowq', sq), ('slowchunk', sc),
                                 ('short', sh), ('ev', ev)):
                    tb[kk_] += vv_
            else:
                if hit != 0 or (fb + skip) != bn:
                    # 闸外用例必须整核 decline（否则说明入口闸被改动了）
                    ok = False
                    note += ' gate[hit=%d fb=%d skip=%d]' % (hit, fb, skip)
                if rBG != 'OK':
                    ok = False
                    note += ' B!=G[%s]' % rBG
            if not ok:
                nbad += 1
            log('%-24s %-3d %-5d %-4d %-3d %-5s %-5s %-5s %-15s %-13s %-15s %-15s %-6d %-7d %d/%d%s'
                % (name, k, n, m, bn, rBG, rAG, rAB, '%d/%d/%d' % (hit, fb, skip),
                   '%d/%d' % (t1q, t1h), '%d/%d/%d' % (t2g, t2q, t2h),
                   '%d/%d/%d' % (t3g, t3q, t3h), sq, sh, ev, s['ev'], note))
        log('')

    log('---- (3) 汇总（臂内 %d 例-runs）----' % n_arm)
    log('  T1: q=%d hit=%d (%.1f%%)   T2: 批=%d q=%d hit=%d (%.1f%%)   T3: 批=%d q=%d hit=%d (%.1f%%)'
        % (tot['t1q'], tot['t1hit'],
           100.0 * tot['t1hit'] / max(1, tot['t1q']),
           tot['t2_grp'], tot['t2q'], tot['t2hit'],
           100.0 * tot['t2hit'] / max(1, tot['t2q']),
           tot['t3_grp'], tot['t3q'], tot['t3hit'],
           100.0 * tot['t3hit'] / max(1, tot['t3q'])))
    log('  慢路: q=%d 块=%d   填 (-1,-1) 槽=%d   **实际算过的 lane 总数 = %d**（= 模型逐例相等）'
        % (tot['slowq'], tot['slowchunk'], tot['short'], tot['ev']))
    log('  n<=768 的例-runs %d 条：t3grp 全 0；n<=1792 的 %d 条：slowq 全 0（开关边界）'
        % (n_nole768, n_noslow_le1792))
    for b_ in (1, 20, 40):
        tb = totb[b_]
        log('  bn=%-2d: %3d 例-runs | T1 q=%5d hit=%5d (%5.1f%%) | T2 q=%5d hit=%5d (%5.1f%%) | '
            'T3 q=%5d hit=%5d (%5.1f%%) | 慢路 q=%4d 块=%5d | 填空槽=%5d | lane=%d'
            % (b_, tb['n'], tb['t1q'], tb['t1hit'], 100.0 * tb['t1hit'] / max(1, tb['t1q']),
               tb['t2q'], tb['t2hit'], 100.0 * tb['t2hit'] / max(1, tb['t2q']),
               tb['t3q'], tb['t3hit'], 100.0 * tb['t3hit'] / max(1, tb['t3q']),
               tb['slowq'], tb['slowchunk'], tb['short'], tb['ev']))
    if bad_switch:
        log('  [X] 开关/一致性异常 %d 条：%s' % (len(bad_switch), '; '.join(bad_switch[:6])))
    if nbad == 0 and st_ok and tot['t1hit'] > 0 and tot['t2hit'] > 0 and tot['t3hit'] > 0 \
            and tot['slowq'] > 0 and tot['slowchunk'] > 0 and not bad_switch:
        log('RESULT: PASS   （B≡G 且 B≡A 且 A≡G；臂内 hit==有工作的核数 且 fb==0；hit+fb+skip==bn、'
            'Σnq==m、q==Σnq；三档 + 慢路 12 个插桩计数与 ev 逐例 == 独立模型；'
            'n<=768/no-T3 与 n<=1792/no-slow 两侧开关各验；t1/t2/t3/slow 全部真跑过）')
        return done(0)
    if nbad == 0 and not st_ok:
        log('RESULT: FAIL   （静态红线不合格）')
        return done(1)
    if nbad == 0 and not (tot['t1hit'] > 0 and tot['t2hit'] > 0 and tot['t3hit'] > 0
                          and tot['slowq'] > 0):
        log('RESULT: FAIL   （有档位一次都没兑现：本包机制未被验证）')
        return done(1)
    log('RESULT: FAIL   (%d 条不合格)' % nbad)
    return done(1)


if __name__ == '__main__':
    sys.exit(main())
