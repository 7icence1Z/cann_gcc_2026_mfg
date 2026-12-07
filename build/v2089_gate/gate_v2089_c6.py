# -*- coding: utf-8 -*-
# =====================================================================
# [v2089-t17-combo] 专项对拍门禁（本包唯一新增门禁；本机 CPU 语义模拟）
#
# 唯一变量：`RadiusUbDirect<2,false>`（c6 臂）新增**第二档**批量预扫
#        `TB2 = 4 × B2 = 1024`，覆盖 `[0,1024)`；第一档 `TB=8/4 × B1=512` **一字未动**。
#        4 × 1024 = 4096 lane 恰好铺满 `d2b/ttb` 的 4096 float 与 `mkb8` 的 512 B ⇒ **零新增 UB**。
#        **host / tiling 一字未动**（`op_host/radius.cpp` 与父包逐字节相同，md5 44e286f7…）。
#
# 为什么改这一段（T16 = `v2088-t16-combo` 的实测事实）：
#   `B1 = 512` 只覆盖 `[0,512)`，判题 c6 上 23%~50% 的查询在 512 前缀里凑不满 `k` ⇒ 掉进逐查询
#   慢路，而慢路第一步永远是从 0 重扫（`S = min(alN,512)` 那一轮对它们必然失败）⇒ 白付
#   「重算 chunk0 + 一次 V→S + 逐命中标量取出」。第二档用 4 条查询一批把 `[0,1024)` 一起算掉。
#
# 三列（同一个二进制，argv 的 mode 选入口）：
#   B = mode 1  本包：`RadiusUbDirect<2,false>`（直呼，b0=LZ 绕过接缝放行）；decline ⇒ 回落 mode 0
#   A = mode 1  **父包 v2072-t11-combo** 的同一条直呼（唯一差别 = 第二档这段代码不存在）
#   G = golden  `tools/radius_ref.py` 的 `window='full'` 格（朴素全扫 [0,N)、升序、全局 j = 判题口径）
#
# ⚠️ 底座为什么是 `v2072-t11-combo`：T15 的 `v2083-us4-slim` 判题 **c2 = cpu_timeout**，不是干净底座；
#   `RadiusUbDirect` 在 v2072 与 v2083 里逐字节相同 ⇒ 本改动与 T15 的三个改动正交，重基不丢字节。
#
# 判据（八条，缺一不算过）：
#   ① B ≡ G 逐 token 全等（输出 int64 ⇒ 逐 token = 逐字节）—— 臂内**全部**用例；
#   ② B ≡ A 逐 token 全等（父/子包只差第二档这段 ⇒ 必须同值：兑现的查询多扫了一段前缀，
#      但前缀内命中数 ≥ k ⇒ 前 k 个命中与慢路逐点扫到满 k 完全相同，first-K 契约不变）；
#   ③ 臂内：`fb == 0 ∧ hit >= 有工作的核数`（AGENTS §7 第 20 条「全部核 ok=1」）；
#   ④ 核账：`hit + fb + skip == bn`，且核内分区 `Σnq == m`（用 L2716-2730 的 qa 公式复算），
#      并与插桩实测 `q` 逐字相等；
#   ⑤ 第一档：插桩 `fast` == numpy 按 float32 逐 op 复刻 `(x0-y0)²+(x1-y1)² ≤ r²` 在 512 前缀上的计数；
#   ⑥ **第二档真的在跑**：插桩 `t2grp/t2q/t2hit` == 独立模型（逐核 → 16 条一组 → 4 条一批收集
#      第一档未兑现者 → 前缀计数 ≥ k 即兑现）逐例相等，且全局 `t2hit > 0`。
#      只报"与基线相同"是零证据；这一条是"机制按 TB2=4/B2=1024 在跑"的唯一证据。
#   ⑦ `alN >= 1024` 的开关本身也要证：n = 512 的用例必须 `t2grp == 0`（同宽无意义，直接不编），
#      n = 513 的用例必须 `t2grp > 0`（边界另一侧）。
#   ⑧ 静态红线：4 文件 `\r\n == 0`、总大小 < 399 360 B、`NOTES.md` 有血统 / `sid: 未发` / 预登记判据。
#
# ⚠️ 本脚本**只证语义**。第二档省下多少 µs 本地一个字都证明不了（无 NPU、无 CANN）。
# ⚠️ 插桩只写进 TU 文本（`-DV2089_MPROBE`），**提交包里一个字节都没有**，判题机构建不定义该宏。
#
# 用法：python -X utf8 -B build/v2089_gate/gate_v2089_c6.py
# 退出码 0 = 八条判据全过。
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
PKG_CHILD = os.path.join(ROOT, 'ops', 'radius', 'v2089-t17-combo')
PKG_PARENT = os.path.join(ROOT, 'ops', 'radius', 'v2072-t11-combo')
SHIM = os.path.join(ROOT, 'build', 'research', '2dtile', 'shim2dt.h')
SORTSTUB = os.path.join(HERE, '_sortstub.h')
DRV = os.path.join(HERE, 'drv2089.cpp')
EXE_C = os.path.join(HERE, '_drv2089.exe')
EXE_P = os.path.join(HERE, '_drv2089_parent.exe')
TU_C = os.path.join(HERE, '_tu2089.cpp')
TU_P = os.path.join(HERE, '_tu2089_parent.cpp')
CASE = os.path.join(HERE, '_case2089.txt')
OUTD = os.path.join(HERE, '_out2089')
LOG = []

GRP = 16          # `RadiusUbDirect` 内 `GRP = 16`
B1 = 512          # 第一档窗口
B2 = 1024         # 第二档窗口（本包新增）
TB2 = 4           # 第二档每批查询数

# 插桩：**只写进 TU 文本**，包内一个字节都没有（判题机不定义 V2089_MPROBE）。
PROBE_DECL = r'''
// [gate/v2089] 两档预扫的插桩（只在 -DV2089_MPROBE 下编进本 TU；提交包内不存在）
#ifdef V2089_MPROBE
static long long g_p289_q = 0;      // 走"批量预扫"的查询总数（= 核内 Σgn）
static long long g_p289_fast = 0;   // 其中**第一档**就兑现的查询数（= Σpopcount(fastMask)，第二档动手前）
static long long g_p289_t2grp = 0;  // 第二档**真的开了**的批数（批内有 ≥1 条第一条未兑现的查询）
static long long g_p289_t2q = 0;    // 第二档试过的查询数（Σnb）
static long long g_p289_t2hit = 0;  // 第二档兑现的查询数（selv >= kk32）
static long long g_p289_g16 = 0;    // gn == GRP ⇒ 16 宽一枪的组数
static long long g_p289_g8  = 0;    // 8 宽尾批的组数
static long long g_p289_g4  = 0;    // 4 宽尾批的组数
static long long g_p289_g1  = 0;    // 全慢路的组数（gn < 4）
#endif
'''

HOOK_BEGIN = r'''#ifdef V2089_MPROBE
        {   // [gate/v2089] 每组的 gn 与 popcount(fastMask)——**第一档刚做完、第二档动手之前**
            uint32_t fmp_ = fastMask; uint32_t cp_ = 0u;
            while (fmp_ != 0u) { cp_ += (fmp_ & 1u); fmp_ >>= 1u; }
            g_p289_q += (long long)gn; g_p289_fast += (long long)cp_;
            if (gn == (int64_t)GRP) { ++g_p289_g16; }
            else if (gn >= 8) { ++g_p289_g8; }
            else if (gn >= 4) { ++g_p289_g4; }
            else { ++g_p289_g1; }
        }
#endif
'''

HOOK_ATT = r'''#ifdef V2089_MPROBE
                { ++g_p289_t2grp; g_p289_t2q += (long long)nb; }
#endif
'''

HOOK_HIT = r'''#ifdef V2089_MPROBE
                        { ++g_p289_t2hit; }
#endif
'''

ANCHOR_BEGIN = '        // [v2089-T2-BEGIN]\n'
ANCHOR_ATT = '                // [v2089-T2-ATT]\n'
ANCHOR_HIT = '                        // [v2089-T2-HIT]\n'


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
    for anchor, hook in ((ANCHOR_BEGIN, HOOK_BEGIN), (ANCHOR_ATT, HOOK_ATT), (ANCHOR_HIT, HOOK_HIT)):
        if pkg == PKG_CHILD:
            if core.count(anchor) != 1:
                raise SystemExit('插桩锚点 %r 命中 %d 次（应为 1）'
                                 % (anchor.strip(), core.count(anchor)))
            core = core.replace(anchor, hook)
    parts = [
        '// 自动生成，勿手改（build/v2089_gate/gate_v2089_c6.py）  pkg=%s' % os.path.basename(pkg),
        SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF,
        shim, sortstub,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        '#define V2089_MPROBE 1',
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
def prefix_count(c, L):
    """逐查询：`x[0:L)` 内 `(x0-y0)² + (x1-y1)² <= r²` 的命中数（按 kernel 的逐 op float32 顺序）。"""
    x = np.asarray(c.x[:L] if c.x.shape[0] > L else c.x, dtype=np.float32)
    y = np.asarray(c.y, dtype=np.float32)
    rf = np.float32(c.r)
    r2 = np.float32(rf * rf)
    dx = (x[None, :, 0] - y[:, None, 0]).astype(np.float32)
    d2 = (dx * dx).astype(np.float32)
    dy = (x[None, :, 1] - y[:, None, 1]).astype(np.float32)
    d2 = (d2 + (dy * dy).astype(np.float32)).astype(np.float32)
    return (d2 <= r2).sum(axis=1).astype(np.int64)


def qa_of(k):
    if k % 8 == 0:
        return 1
    if k % 4 == 0:
        return 2
    if k % 2 == 0:
        return 4
    return 8


def kernel_partition(m, bn, k):
    """复刻 `RadiusUbDirect` L2719-2730 的**核内**分区（`bid/bn` 全局等分 + qa 外扩 + clip）。"""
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
    """复刻本包两档预扫的**覆盖 + 兑现**：返回 dict（fast/t2grp/t2q/t2hit/covered）。"""
    n = int(c.ptr_x[-1])
    m = int(c.ptr_y[-1])
    k = int(c.k)
    cnt512 = prefix_count(c, B1)
    t2_on = (((n + 511) // 512) * 512) >= 1024          # kernel 的 `alN >= 1024u` 开关
    cnt1024 = prefix_count(c, B2) if t2_on else None
    fast = t2grp = t2q = t2hit = covered = 0
    for (q0, q1) in kernel_partition(m, bn, k):
        nq = q1 - q0
        for gb in range(0, nq, GRP):
            gn = min(GRP, nq - gb)
            idx = [q0 + gb + t for t in range(gn)]
            hit = [False] * gn
            cov = [False] * gn
            qb = 0                                       # 第一档：8 宽满批 → 4 宽尾批
            while qb + 8 <= gn:
                for t in range(8):
                    cov[qb + t] = True
                    hit[qb + t] = cnt512[idx[qb + t]] >= k
                qb += 8
            while qb + 4 <= gn:
                for t in range(4):
                    cov[qb + t] = True
                    hit[qb + t] = cnt512[idx[qb + t]] >= k
                qb += 4
            covered += sum(cov)
            fast += sum(hit)
            if cnt1024 is None:
                continue
            for t0 in range(0, GRP, TB2):                 # 第二档：4 条一批，最多 2 批
                miss = [t for t in range(t0, min(t0 + TB2, gn)) if not hit[t]]
                if not miss:
                    continue
                t2grp += 1
                t2q += len(miss)
                for t in miss:
                    if cnt1024[idx[t]] >= k:
                        hit[t] = True
                        t2hit += 1
    return dict(fast=fast, t2grp=t2grp, t2q=t2q, t2hit=t2hit, covered=covered)


def calib_fast(gx, gy, k, target, lo=0.25, hi=395.0):
    """二分 r 让 `P(512 前缀命中数 >= k)` 命中 target（p 对 r 单调递增）。"""
    if target <= 0.0:
        return float(lo)
    if target >= 1.0:
        return float(hi)
    probe = REF._mk_case(gx, gy, 1.0, k, [0, int(gx.shape[0])], [0, int(gy.shape[0])])
    for _ in range(40):
        mid = 0.5 * (lo + hi)
        probe = probe._replace(r=float(mid))
        p = float((prefix_count(probe, B1) >= k).mean())
        if p < target:
            lo = mid
        else:
            hi = mid
    return float(0.5 * (lo + hi))


def calib_t2(gx, gy, k, target=0.5):
    """网格扫 r，让「第一档未兑现的查询里被第二档救回来的比例」尽量接近 target。"""
    n = int(gx.shape[0])
    m = int(gy.shape[0])
    best = None
    for r in np.linspace(0.5, 160.0, 96):
        c = REF._mk_case(gx, gy, float(r), k, [0, n], [0, m])
        s = sim(c, 40)
        if s['t2q'] <= 0:
            continue
        f = s['t2hit'] / float(s['t2q'])
        sc = abs(f - target)
        if best is None or sc < best[0]:
            best = (sc, float(r), s['t2hit'], s['t2q'])
    if best is None:
        return 1.0
    return best[1]


def cmp_tok(a, b):
    ta, tb = a.split(), b.split()
    if len(ta) != len(tb):
        return 'LEN %d/%d' % (len(ta), len(tb))
    bad = sum(1 for x, y in zip(ta, tb) if x != y)
    return 'OK' if bad == 0 else 'DIFF %d' % bad


def gold_text(case):
    """朴素全扫 `[0,N)` 的 golden（`radius_ref` 的 `window='full'` 格），渲染成可逐 token 比的字节串。"""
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
    """复刻 `RadiusUbDirect` 的入口闸（L2697-2723）⇒ 本用例"该不该进臂"。"""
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
# 用例表（42 条；A~F 覆盖 k/n/m/密度/闸外/批宽，G 组专打第二档）
# ---------------------------------------------------------------------------
def build_cases():
    C = []
    rng = np.random.default_rng(2089)

    def pts(n, m, d=2, seed=None):
        r = rng if seed is None else np.random.default_rng(seed)
        return cloud(r, n, d), cloud(r, m, d)

    # ---- A 组：n 覆盖（m=64 ⇒ bn=40 下每核仍有工作；k=11 使 k%8≠0）----
    for n in (128, 255, 256, 257, 511, 512, 1024, 4096, 7999):
        gx, gy = pts(n, 64, 2, seed=1000 + n)
        C.append(mk('n%d-m64-k11-dn' % n, gx, gy, 11, calib_fast(gx, gy, 11, 1.0)))

    # ---- B 组：k 覆盖（n=1024、m=17）----
    for k in (1, 7, 8, 9, 16, 25, 31, 32):
        gx, gy = pts(1024, 17, 2, seed=2000 + k)
        C.append(mk('k%d-n1024-m17-dn' % k, gx, gy, k, calib_fast(gx, gy, k, 1.0)))

    # ---- C 组：m 覆盖（n=1024、k=25）----
    for m in (1, 7, 15, 16, 63, 64, 100, 1280):
        gx, gy = pts(1024, m, 2, seed=3000 + m)
        C.append(mk('m%d-n1024-k25-dn' % m, gx, gy, 25, calib_fast(gx, gy, 25, 1.0)))

    # ---- D 组：三种密度（n=1024、m=16、k=25）----
    gx, gy = pts(1024, 16, 2, seed=4001)
    C.append(mk('dn-p100-n1024-m16-k25', gx, gy, 25, calib_fast(gx, gy, 25, 1.0)))
    C.append(mk('mx-p050-n1024-m16-k25', gx, gy, 25, calib_fast(gx, gy, 25, 0.5)))
    C.append(mk('sp-p000-n1024-m16-k25', gx, gy, 25, 0.5))

    # ---- E 组：退化 / 闸外 ----
    gx, gy = pts(1024, 16, 2, seed=5001)
    C.append(mk('dg-r0-n1024-m16-k25', gx, gy, 25, 0.0))
    gx, gy = pts(1024, 16, 2, seed=5002)
    C.append(mk('ig-dn-n1024-m16-k25', gx, gy, 25, 400.0, ign=True))
    gx, gy = pts(1024, 16, 2, seed=5003)
    C.append(mk('ig-sp-n1024-m16-k31', gx, gy, 31, 2.0, ign=True))
    gx, gy = pts(7999, 100, 2, seed=5004)
    C.append(mk('hg-n7999-m100-k31-dn', gx, gy, 31, calib_fast(gx, gy, 31, 1.0)))
    gx, gy = pts(4096, 64, 2, seed=5005)
    C.append(mk('hg-n4096-m64-k25-p050', gx, gy, 25, calib_fast(gx, gy, 25, 0.5)))
    gx, gy = pts(1024, 16, 3, seed=5006)
    C.append(mk('ng-d3-n1024-m16-k25', gx, gy, 25, 400.0))

    # ---- F 组：`bn=40` 下的**批宽覆盖**（m/40 = 16 / 12.8 / 12 / 8 ⇒ gn = 16 / 12~13 / 12 / 8）----
    for m in (320, 480, 512, 640):
        gx, gy = pts(1024, m, 2, seed=6000 + m)
        C.append(mk('tw-m%d-n1024-k25-dn' % m, gx, gy, 25, calib_fast(gx, gy, 25, 1.0)))

    # ---- G 组：**专打第二档**（r 校准到 512 前缀凑不满、1024 前缀能凑满 ≈ 一半）----
    gx, gy = pts(513, 64, 2, seed=7001)          # 边界：alN = 1024 ⇒ 第二档刚打开
    C.append(mk('t2-n513-m64-k25', gx, gy, 25, calib_t2(gx, gy, 25)))
    gx, gy = pts(1536, 64, 2, seed=7002)         # 中段：第二档覆盖 [0,1024)，n = 1536 仍有一截在窗口外
    C.append(mk('t2-n1536-m64-k11', gx, gy, 11, calib_t2(gx, gy, 11)))
    gx, gy = pts(2048, 17, 2, seed=7003)         # 稀疏 m、k=25
    C.append(mk('t2-n2048-m17-k25', gx, gy, 25, calib_t2(gx, gy, 25)))
    gx, gy = pts(8192, 17, 2, seed=7004)         # 上界：n = 8192（alN 上限）、k = 31
    C.append(mk('t2-n8192-m17-k31', gx, gy, 31, calib_t2(gx, gy, 31)))
    return C


def static_check():
    ok = True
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
    log('  4 文件总大小 %d B（红线 < 399360）%s' % (tot, ' OK' if tot < 399360 else ' [X]'))
    ok = ok and tot < 399360
    # host 必须与父包逐字节相同（本包不动 host / tiling）
    import hashlib
    hc = hashlib.md5(io.open(os.path.join(PKG_CHILD, 'op_host', 'radius.cpp'), 'rb').read()).hexdigest()
    hp = hashlib.md5(io.open(os.path.join(PKG_PARENT, 'op_host', 'radius.cpp'), 'rb').read()).hexdigest()
    log('  host/radius.cpp md5 %s vs 父包 %s %s' % (hc[:12], hp[:12], 'OK' if hc == hp else '[X]'))
    ok = ok and (hc == hp)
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
    log('=' * 150)
    log('[v2089-t17-combo] 专项对拍：`RadiusUbDirect<2,false>` 新增第二档批量预扫 `[0,1024)`（TB2=4）')
    log('  B = 本包 `RadiusUbDirect<2,false>` 直呼（decline ⇒ 回落生产臂）')
    log('  A = 父包 v2072 的同一条直呼（唯一差别 = 第二档这段代码不存在）')
    log('  G = radius_ref `window=full`（朴素全扫 [0,N)、升序、全局 j = 判题 golden 口径）')
    log('  插桩（仅 TU 内，`-DV2089_MPROBE`）：q = 走批量预扫的查询数；fast = 第一档兑现数（第二档动手前）；')
    log('      t2grp/t2q/t2hit = 第二档开的批数 / 试的查询数 / 兑现数；sim 列 = 独立模型预测（必须逐例相等）')
    log('=' * 150)
    log('---- (1) 静态红线 ----')
    st_ok = static_check()
    log('')
    compose(PKG_CHILD, EXE_C, TU_C)
    compose(PKG_PARENT, EXE_P, TU_P)
    log('  编译 OK：%s / %s' % (os.path.basename(EXE_C), os.path.basename(EXE_P)))
    log('')

    log('%-26s %-4s %-5s %-5s %-4s %-6s %-6s %-6s %-14s %-6s %-13s %-9s %s'
        % ('case', 'k', 'n', 'm', 'bn', 'B==G', 'A==G', 'B==A', 'hit/fb/skip',
           'fast', 't2g/q/hit', 'q/Σnq', 'note'))
    log('-' * 150)

    cases = build_cases()
    nbad = 0
    nfast_total = 0
    t2_total = [0, 0, 0]
    t2_case_hits = 0
    n512_t2 = 0     # n == 512 的用例里第二档**不该**开
    n513_t2 = 0     # n == 513 的用例里第二档**必须**开
    for bn in (1, 40):
        log('---- (2) bn = %d%s ----' % (bn, ' [判题 ms 拓扑，c6 在这一档]' if bn == 40 else ''))
        for case in cases:
            name, c = case
            k, n, m = int(c.k), int(c.ptr_x[-1]), int(c.ptr_y[-1])
            g = gold_text(case)
            rawB, stB = run(EXE_C, 'c', 1, case, bn)
            rawA, _ = run(EXE_P, 'p', 1, case, bn)
            rBG, rAG, rAB = cmp_tok(rawB, g), cmp_tok(rawA, g), cmp_tok(rawB, rawA)
            hit, fb, skip = stB.get('hit', 0), stB.get('fb', 0), stB.get('skip', 0)
            qprobe, fast = stB.get('q', -1), stB.get('fast', 0)
            t2g, t2q, t2h = stB.get('t2grp', 0), stB.get('t2q', 0), stB.get('t2hit', 0)
            seg = kernel_partition(m, bn, k)
            sumnq = sum(b - a for a, b in seg)
            ok_elig = eligible(c, bn)
            s = sim(c, bn)
            note = ''
            ok = True
            if rAB != 'OK':
                ok = False
                note += 'B!=A(%s) ' % rAB
            if ok_elig and rBG != 'OK':
                # 严格判据只对**臂内**用例成立：只有这些用例才真跑本包的变量。
                ok = False
                note += 'B!=G(%s) ' % rBG
            if hit + fb + skip != bn:
                ok = False
                note += '核账 %d!=%d ' % (hit + fb + skip, bn)
            if sumnq != m:
                ok = False
                note += 'Σnq %d!=m %d ' % (sumnq, m)
            if ok_elig:
                # `hit` = `RadiusUbDirect` 返回 true 的核数，**含**`q1<=q0` 的对齐空核；
                # 有工作的核数 = len(seg) ⇒ 只要求 `hit >= len(seg) ∧ fb == 0`（一个核都不许回退）。
                if not (fb == 0 and hit >= len(seg)):
                    ok = False
                    note += '进臂 hit=%d(fb=%d)/有工作 %d 核 ' % (hit, fb, len(seg))
                if qprobe != sumnq:
                    ok = False
                    note += '插桩 q %d!=Σnq %d ' % (qprobe, sumnq)
                if fast != s['fast']:
                    ok = False
                    note += 'fast %d!=模型 %d ' % (fast, s['fast'])
                for got, exp, nm in ((t2g, s['t2grp'], 't2grp'), (t2q, s['t2q'], 't2q'),
                                     (t2h, s['t2hit'], 't2hit')):
                    if got != exp:
                        ok = False
                        note += '%s %d!=模型 %d ' % (nm, got, exp)
                if fast == 0 and t2h == 0:
                    note += '[全慢路] '
            else:
                if hit != 0 or qprobe != 0 or t2g != 0 or t2q != 0 or t2h != 0:
                    ok = False
                    note += '闸外却进臂 hit=%d q=%d t2=%d/%d/%d ' % (hit, qprobe, t2g, t2q, t2h)
                else:
                    note += '闸外 fail-closed OK '
            if rAG != 'OK':
                note += '(A!=G %s，父包同性质)' % rAG
            # 判据 ⑦：`alN >= 1024` 开关两侧各要一个方向
            if ok_elig and n == 512 and t2g != 0:
                ok = False
                note += '[n=512 却开了第二档] '
            if ok_elig and n == 513 and bn == 40 and t2g == 0:
                ok = False
                note += '[n=513 第二档没开] '
            if n == 512 and t2g == 0:
                n512_t2 += 1
            if n == 513 and t2g > 0:
                n513_t2 += 1
            nfast_total += fast
            t2_total[0] += t2g
            t2_total[1] += t2q
            t2_total[2] += t2h
            if t2h > 0:
                t2_case_hits += 1
            nbad += 0 if ok else 1
            log('%-26s %-4d %-5d %-5d %-4d %-6s %-6s %-6s %3d/%-3d/%-4d %-6d %3d/%-3d/%-4d %4d/%-5d %s'
                % (name, k, n, m, bn, rBG, rAG, rAB, hit, fb, skip, fast,
                   t2g, t2q, t2h, qprobe, sumnq, note.strip()))

    log('')
    log('---- (3) bn = 20（判题 µs 拓扑；同一批用例抽 4 条）----')
    for nm in ('m1280-n1024-k25-dn', 'tw-m640-n1024-k25-dn', 'hg-n7999-m100-k31-dn',
               't2-n1536-m64-k11'):
        case = [x for x in cases if x[0] == nm][0]
        name, c = case
        k, n, m = int(c.k), int(c.ptr_x[-1]), int(c.ptr_y[-1])
        g = gold_text(case)
        rawB, stB = run(EXE_C, 'c', 1, case, 20)
        rawA, _ = run(EXE_P, 'p', 1, case, 20)
        rBG, rAB = cmp_tok(rawB, g), cmp_tok(rawB, rawA)
        hit, fb, skip = stB.get('hit', 0), stB.get('fb', 0), stB.get('skip', 0)
        seg = kernel_partition(m, 20, k)
        sumnq = sum(b - a for a, b in seg)
        el = eligible(c, 20)
        s = sim(c, 20)
        if el:
            ok = (rBG == 'OK' and rAB == 'OK' and hit + fb + skip == 20
                  and sumnq == m and stB.get('q', -1) == sumnq
                  and fb == 0 and hit >= len(seg)
                  and stB.get('fast', 0) == s['fast']
                  and stB.get('t2grp', 0) == s['t2grp']
                  and stB.get('t2q', 0) == s['t2q']
                  and stB.get('t2hit', 0) == s['t2hit'])
        else:
            ok = (rAB == 'OK' and hit == 0 and stB.get('q', 0) == 0
                  and stB.get('t2grp', 0) == 0)
        nfast_total += stB.get('fast', 0)
        t2_total[0] += stB.get('t2grp', 0)
        t2_total[1] += stB.get('t2q', 0)
        t2_total[2] += stB.get('t2hit', 0)
        nbad += 0 if ok else 1
        log('%-26s %-4d %-5d %-5d %-4d %-6s %-6s %-6s %3d/%-3d/%-4d %-6d %3d/%-3d/%-4d %4d/%-5d %s'
            % (name, k, n, m, 20, rBG, 'n/a' if not el else rBG, rAB, hit, fb, skip,
               stB.get('fast', 0), stB.get('t2grp', 0), stB.get('t2q', 0), stB.get('t2hit', 0),
               stB.get('q', -1), sumnq, '' if ok else '[X] 不合格'))

    log('')
    log('汇总：不合格 %d 条；第一档兑现合计 %d 次；第二档 开批 %d / 试 %d 条 / 兑现 %d 条'
        % (nbad, nfast_total, t2_total[0], t2_total[1], t2_total[2]))
    log('      n=512（第二档应关）%d 例；n=513（第二档应开且有兑现）%d 例；有兑现的用例 %d 条'
        % (n512_t2, n513_t2, t2_case_hits))
    if nbad == 0 and nfast_total > 0 and t2_total[2] > 0 and st_ok:
        log('RESULT: PASS   （B≡G 且 B≡A 逐 token 全等；臂内 hit==有工作的核数 且 fb==0；'
            'hit+fb+skip==bn、Σnq==m；第一档 fast 与第二档 t2grp/t2q/t2hit 逐例 == 独立模型；'
            'n=512/513 两侧开关各验一次）')
        return done(0)
    if nbad == 0 and not st_ok:
        log('RESULT: FAIL   （静态红线不合格）')
        return done(1)
    if nbad == 0 and nfast_total == 0:
        log('RESULT: FAIL   （第一档 fastMask 从未置位："相同"是零证据）')
        return done(1)
    if nbad == 0 and t2_total[2] == 0:
        log('RESULT: FAIL   （第二档一次都没兑现：本包机制未被验证）')
        return done(1)
    log('RESULT: FAIL   (%d 条不合格)' % nbad)
    return done(1)


if __name__ == '__main__':
    sys.exit(main())
