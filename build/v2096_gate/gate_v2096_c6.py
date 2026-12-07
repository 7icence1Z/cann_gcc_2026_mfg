# -*- coding: utf-8 -*-
# =====================================================================
# [v2096-c6-ubfold-kpad32] 专项对拍门禁（本包唯一门禁；本机 CPU 语义模拟）
#
# 唯一变量：`RadiusUbDirect<2,false>`（c6 臂）**一个函数**，两处改动：
#   M1 快路：父包「逐查询标量读 y + 4~8 条标量 `Adds`」⇒ 本包「4-Query 全平面折叠：
#      `Gather` 把 4 条查询的 y 广播成 2048 lane（零 `yi.GetValue`）+ 每轴 1 条 `Sub`」；
#   M2 慢路：父包「逐命中标量 `SetValue`」⇒ 本包「命中槽批量向量写（h 8 对齐 + 长度 8 的倍数）
#      + 尾巴 ≤7 条标量」，并把 `tmp1.GetValue(kk-1) >= 0` 换成 `selv >= kk`（等价、省一条 V→S）。
#   取点窗口（S=min(alN,512) 快窗 → 2048 续扫 → 全慢路）与 first-K 截断语义**一字不改**、
#   **host / tiling 三个文件与父包逐字节相同**（第 ⑩ 条核 md5 + 函数外逐字节相同）。
#
# 三列（同一个二进制，argv 的 mode 选入口）：
#   B = mode 1  本包 `RadiusUbDirect<2,false>`（直呼；decline ⇒ 回落生产臂）
#   A = mode 1  **父包 v2072-t11-combo** 的同一条直呼（唯一差别 = 上面那两处搬运形态）
#   G = golden  `tools/radius_ref.py` 的 `window='full'` 格（朴素全扫 [0,N)、升序、全局 j）
#
# 判据（缺一不算过）：
#   ① B ≡ G 逐 token 全等（输出 int64 ⇒ 逐 token = 逐字节）—— 臂内**全部**用例；
#   ② B ≡ A 逐 token 全等（父/子只差搬运形态；first-K 契约下逐点相同）；
#   ③ A ≡ G（父包自证：防止把驱动/参考的错记到本包头上）；
#   ④ 臂内 `fb == 0` 且 `hit == bn - skip`（AGENTS §7 第 20 条「全部核 ok=1」）；
#   ⑤ 核账：`hit + fb + skip == bn`、`Σnq == m`、插桩 `q == Σnq`；
#   ⑥ **M1 机制在跑**：`m1grp == Σ_组 floor(gn/4)`、`m1lane == 2048*m1grp`、`fastq` 逐例 == 模型；
#      全局 `m1grp > 0 ∧ fastq > 0`（4-Query 折叠批真的开过、512 快窗真的兑现过）；
#   ⑦ **M2 机制在跑**：`m2chunk/m2selv/m2nh/m2vec/m2tail/slowq` 逐例 == 模型
#      （模型逐查询复刻 2048-lane 块、`nh = min(hits, k-h)`、`nhv = (h%8==0) ? nh&~7 : 0`）；
#      全局 `slowq > 0 ∧ m2vec > 0 ∧ m2tail > 0`，且恒等式 **`m2vec + m2tail == m2nh`**
#      （每个命中槽恰好走一次批量写或一次尾巴标量写 ⇒ 一处漏写/重写都会破）；
#   ⑧ 空槽：`hit` 的查询不进慢路（模型与插桩逐例相等已覆盖）；
#   ⑨ 静态红线：4 文件 `\r\n == 0`、总大小 < 399 360 B、host/tiling 与父包 md5 相同、
#      `op_kernel/radius.cpp` **函数外逐字节相同**、`NOTES.md` 有血统 / `sid: 未发` / 预登记判据。
#
# ⚠️ 本脚本**只证语义**。省多少 µs 本地一个字都证明不了（无 NPU、无 CANN）。
# ⚠️ 插桩只写进 TU 文本（`-DV2096_MPROBE`），**提交包里一个字节都没有**。
#
# 用法：python -X utf8 -B build/v2096_gate/gate_v2096_c6.py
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
PKG_CHILD = os.path.join(ROOT, 'ops', 'radius', 'v2096-c6-ubfold-kpad32')
PKG_PARENT = os.path.join(ROOT, 'ops', 'radius', 'v2072-t11-combo')
SHIM = os.path.join(ROOT, 'build', 'research', '2dtile', 'shim2dt.h')
SORTSTUB = os.path.join(HERE, '_sortstub.h')
DRV = os.path.join(HERE, 'drv2096.cpp')
EXE_C = os.path.join(HERE, '_drv2096.exe')
EXE_P = os.path.join(HERE, '_drv2096_parent.exe')
TU_C = os.path.join(HERE, '_tu2096.cpp')
TU_P = os.path.join(HERE, '_tu2096_parent.cpp')
CASE = os.path.join(HERE, '_case2096.txt')
OUTD = os.path.join(HERE, '_out2096')
LOG = []

GRP = 16          # `RadiusUbDirect` 内 `GRP = 16`
W1 = 512          # 快窗 = 512 lane
W2 = 2048         # 续扫上界
GFAR = 3.0e38     # `GRID_FAR`（补位 → d2 = inf ⇒ 掩码恒 0）

# 插桩：**只写进 TU 文本**，包内一个字节都没有（判题机不定义 V2096_MPROBE）。
PROBE_DECL = r'''
// [gate/v2096] M1/M2 机制的插桩（只在 -DV2096_MPROBE 下编进本 TU；提交包内不存在）
#ifdef V2096_MPROBE
static long long g_p296_q = 0;        // 核内处理的查询数（= Σgn）
static long long g_p296_m1grp = 0;    // 4-Query 折叠批的个数
static long long g_p296_m1lane = 0;   // 折叠批铺过的 lane 总数（= 2048*m1grp）
static long long g_p296_fastq = 0;    // 512/2048 窗内即兑现的查询数（不进慢路）
static long long g_p296_slowq = 0;    // 进全慢路的查询数
static long long g_p296_m2chunk = 0;  // 慢路 2048-lane 块数
static long long g_p296_m2selv = 0;   // 块内命中数之和（未截断）
static long long g_p296_m2nh = 0;     // 块内**实际写入**的命中槽数之和（截断后）
static long long g_p296_m2vec = 0;    // 批量向量写的命中槽数
static long long g_p296_m2tail = 0;   // 尾巴标量写的命中槽数
#endif
'''

HOOK_Q = r'''#ifdef V2096_MPROBE
        g_p296_q += (long long)gn;
#endif'''
HOOK_M1 = r'''#ifdef V2096_MPROBE
            { ++g_p296_m1grp; g_p296_m1lane += 2048; }
#endif'''
HOOK_FAST = r'''#ifdef V2096_MPROBE
                { ++g_p296_fastq; }
#endif'''
HOOK_SLOW = r'''#ifdef V2096_MPROBE
                { ++g_p296_slowq; }
#endif'''
HOOK_CHUNK = r'''#ifdef V2096_MPROBE
                    { ++g_p296_m2chunk;
                      g_p296_m2selv += (long long)selv;
                      g_p296_m2nh += (long long)nh; }
#endif'''
HOOK_VEC = r'''#ifdef V2096_MPROBE
                            { g_p296_m2vec += (long long)nhv; }
#endif'''
HOOK_TAIL = r'''#ifdef V2096_MPROBE
                            { ++g_p296_m2tail; }
#endif'''

HOOKS = [
    ('//   [v2096-Q] 核内处理的查询数', HOOK_Q),
    ('//   [v2096-M1] 4-Query 批：2 条 `Gather` + 7 条向量 op 覆盖 2048 lane', HOOK_M1),
    ('//   [v2096-FAST] 慢路外的 512/2048 窗内即兑现', HOOK_FAST),
    ('//   [v2096-SLOW] 进全慢路的查询', HOOK_SLOW),
    ('//   [v2096-M2CHUNK] 每 2048 lane 的慢路块：selv / nh', HOOK_CHUNK),
    ('//   [v2096-M2VEC] 批量写的命中槽数', HOOK_VEC),
    ('//   [v2096-M2TAIL] 尾巴标量槽数', HOOK_TAIL),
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
        '// 自动生成，勿手改（build/v2096_gate/gate_v2096_c6.py）  pkg=%s' % os.path.basename(pkg),
        SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF,
        shim, sortstub,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        '#define V2096_MPROBE 1',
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


# ---------------------------------------------------------------------------
# 用例生成
# ---------------------------------------------------------------------------
def cloud(rng, cnt, d, half=400, step=0.5):
    return (rng.integers(-half, half + 1, size=(cnt, d)) * step).astype(np.float32)


def mk(name, gx, gy, k, r, ign=False, dtype='f32'):
    n = int(gx.shape[0])
    m = int(gy.shape[0])
    c = REF._mk_case(gx, gy, r, k, [0, n], [0, m], ignore_same=ign, dtype=dtype)
    return (name, c)


def r2v(r):
    rf = np.float32(r)
    return np.float32(rf * rf)


def d2_pair(gx, gy):
    """逐对 `(x0-y0)² + (x1-y1)²`（与 kernel 逐 op 同序，全 float32），`[n, alN)` 补 GRID_FAR。"""
    n = int(gx.shape[0])
    alN = ((n + 511) // 512) * 512
    x = np.full((alN, 2), GFAR, dtype=np.float32)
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
    """二分 r 让「窗口 [0,win) 内命中数 >= k」的查询比例命中 target。"""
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


# ---------------------------------------------------------------------------
# 独立模型（与 v2096 内核逐 op 同序）
# ---------------------------------------------------------------------------
def sim296(n, m, k, mk_, bn):
    alN = ((n + 511) // 512) * 512
    nu = alN >> 9
    kk = k
    D = dict(q=0, m1grp=0, m1lane=0, fastq=0, slowq=0, slowhit=0,
             m2chunk=0, m2selv=0, m2nh=0, m2vec=0, m2tail=0)
    for (q0, q1) in kernel_partition(m, bn, k):
        nq = q1 - q0
        gb = 0
        while gb < nq:
            gn = min(GRP, nq - gb)
            idx = [q0 + gb + t for t in range(gn)]
            D['q'] += gn
            nb = gn // 4
            D['m1grp'] += nb
            D['m1lane'] += 2048 * nb
            fast = [False] * gn
            for t in range(4 * nb):                      # 折叠批只覆盖 floor(gn/4)*4 条
                if int(mk_[idx[t], 0:W1].sum()) >= kk:
                    fast[t] = True
            for t in range(gn):
                if fast[t]:
                    continue
                row = mk_[idx[t]]
                S = min(alN, W1)                         # 快窗
                hitf = int(row[0:S].sum()) >= kk
                if (not hitf) and (not (S >= alN or S >= W2)):
                    S = alN if alN < W2 else W2           # 续扫一档
                    hitf = int(row[0:S].sum()) >= kk
                if hitf:
                    D['fastq'] += 1                      # 慢路自己的快速判据也兑现
                    continue
                D['slowq'] += 1
                h = 0
                u0 = 0
                while u0 < nu and h < kk:
                    mm = min(4, nu - u0)
                    cnt = mm * 512
                    selv = int(row[u0 * 512: u0 * 512 + cnt].sum())
                    nh = selv
                    if nh > (kk - h):
                        nh = kk - h
                    D['m2chunk'] += 1
                    D['m2selv'] += selv
                    D['m2nh'] += nh
                    if nh > 0:
                        nhv = (nh & ~7) if (h & 7) == 0 else 0
                        D['m2vec'] += nhv
                        D['m2tail'] += nh - nhv
                        h += nh
                    u0 += 4
                if h >= kk:
                    D['slowhit'] += 1
            gb += GRP
    return D


def sim(c, bn):
    return sim296(int(c.ptr_x[-1]), int(c.ptr_y[-1]), int(c.k), masks_of(c), bn)


def calib_slow(d2, n, k, target=0.7):
    """网格扫 r，让「进慢路的查询里被慢路填满 k 的比例」接近 target（保证慢路真的在扫且扫得动）。"""
    m = int(d2.shape[0])
    best = None
    for r in np.linspace(0.5, 120.0, 50):
        s = sim296(n, m, k, d2 <= r2v(r), 40)
        if s['slowq'] <= 0 or s['m2vec'] <= 0:
            continue
        f = s['slowhit'] / float(s['slowq'])
        sc = abs(f - target)
        if best is None or sc < best[0]:
            best = (sc, float(r), s['slowq'], s['m2vec'], s['m2tail'])
    if best is None:
        return 1.0
    return best[1]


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


def build_cases():
    C = []
    rng = np.random.default_rng(2096)

    def pts(n, m, d=2, seed=None):
        r = rng if seed is None else np.random.default_rng(seed)
        return cloud(r, n, d), cloud(r, m, d)

    def add(name, gx, gy, k, d2, r):
        C.append(mk(name, gx, gy, k, r))

    # ---- A 组：n 边界 × **稠密**（90% 查询在 512 快窗内凑满 k ⇒ M1 折叠批兑现为主）----
    for n in (512, 513, 769, 1024, 1792, 2048, 4096, 8192):
        gx, gy = pts(n, 64, 2, seed=1000 + n)
        d2 = d2_pair(gx, gy)
        add('A-n%d-m64-k11-dn' % n, gx, gy, 11, d2, calib_d2(d2, 11, W1, 0.90))

    # ---- B 组：**中密**（一半查询 512 窗内就满、一半要续扫/慢路）----
    for n in (512, 768, 1024, 1793, 2048, 4096, 8192):
        gx, gy = pts(n, 64, 2, seed=2000 + n)
        d2 = d2_pair(gx, gy)
        add('B-n%d-m64-k25-mx' % n, gx, gy, 25, d2, calib_d2(d2, 25, W1, 0.45))

    # ---- C 组：**稀疏**（慢路有活干；r 用网格扫挑"慢路填满率 ~0.7"）----
    for n in (1024, 1793, 2048, 4096, 8192):
        gx, gy = pts(n, 64, 2, seed=3000 + n)
        d2 = d2_pair(gx, gy)
        add('C-n%d-m64-k17-sp' % n, gx, gy, 17, d2, calib_slow(d2, n, 17, 0.7))
    for (n, m, k, sd) in ((1793, 17, 17, 3100), (8192, 17, 31, 3101)):
        gx, gy = pts(n, m, 2, seed=sd)
        d2 = d2_pair(gx, gy)
        add('C-n%d-m%d-k%d-sp' % (n, m, k), gx, gy, k, d2, calib_slow(d2, n, k, 0.5))

    # ---- D 组：k 全覆盖（n=2048；k=1/3 的 m 放大到 bn=40 下仍进臂）----
    for k in (1, 3, 5, 7, 9, 13, 15, 19, 21, 23, 27, 29, 31):
        m = 320 if k == 1 else (96 if k == 3 else 64)
        gx, gy = pts(2048, m, 2, seed=4000 + k)
        d2 = d2_pair(gx, gy)
        add('D-k%d-n2048-m%d-mx' % (k, m), gx, gy, k, d2, calib_d2(d2, k, W1, 0.50))
    return C


# ---------------------------------------------------------------------------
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
        if not os.path.isfile(p):
            log('  [X] 缺文件 %s' % p)
            return False
        b = io.open(p, 'rb').read()
        tot += len(b)
        crlf = b.count(b'\r\n')
        if crlf != 0:
            log('  [X] %s CRLF=%d' % (os.path.basename(p), crlf))
            ok = False
    log('  4 文件 %d B（< 399360 : %s）、CRLF 全 0 : %s' % (tot, 'OK' if tot < 399360 else '[X]',
                                                        'OK' if ok else '[X]'))
    ok = ok and tot < 399360

    for rel in (('op_kernel', 'radius_tiling.h'), ('op_kernel', 'tiling_key_radius.h'), ('op_host', 'radius.cpp')):
        a = md5(os.path.join(PKG_CHILD, *rel))
        b = md5(os.path.join(PKG_PARENT, *rel))
        if a != b:
            log('  [X] %s 与父包 md5 不同' % '/'.join(rel))
            ok = False
    log('  host / tiling 三文件与父包逐字节相同 : %s' % ('OK' if ok else '[X]'))

    START_C = '// ======== [v2096 '
    START_P = '// ======== [v1982 · 模块 M3]'
    ENDLN = '#endif  // RADIUS_HAVE_VEC'
    cs = io.open(files[0], encoding='utf-8', newline='').read()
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
           len(ps[pi:pj].encode('utf-8')), len(cs[ci:cj].encode('utf-8'))))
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
        % (len(t.encode('utf-8')), 'OK' if not miss else ' [X]'))
    return ok


KEYS = ('q', 'm1grp', 'm1lane', 'fastq', 'slowq', 'm2chunk', 'm2selv', 'm2nh', 'm2vec', 'm2tail')


def main():
    def done(rc):
        with io.open(os.path.join(HERE, '_log_gate.txt'), 'w', encoding='utf-8', newline='\n') as f:
            f.write('\n'.join(LOG) + '\n')
        return rc

    os.makedirs(OUTD, exist_ok=True)
    log('=' * 168)
    log('[v2096-c6-ubfold-kpad32] 专项对拍：`RadiusUbDirect<2,false>` 换成 '
        '**M1 4-Query 全平面折叠（`Gather` 查询广播，零 `yi.GetValue`）+ M2 慢路命中槽批量向量写**')
    log('  B = 本包直呼（decline ⇒ 回落生产臂）   A = 父包 v2072 的同一条直呼   G = radius_ref window=full')
    log('  插桩（仅 TU 内，`-DV2096_MPROBE`）：m1grp/m1lane/fastq/slowq/m2chunk/m2selv/m2nh/m2vec/m2tail')
    log('=' * 168)
    log('---- (1) 静态红线 ----')
    st_ok = static_check()
    log('')
    compose(PKG_CHILD, EXE_C, TU_C)
    compose(PKG_PARENT, EXE_P, TU_P)
    log('  编译 OK：%s / %s' % (os.path.basename(EXE_C), os.path.basename(EXE_P)))
    log('')

    log('%-24s %-3s %-5s %-4s %-3s %-5s %-5s %-5s %-13s %-12s %-13s %-19s %-13s'
        % ('case', 'k', 'n', 'm', 'bn', 'B==G', 'A==G', 'B==A', 'hit/fb/skip',
           'm1g/lane', 'q/fast/slow', 'chunk/selv/nh', 'vec/tail/nh'))
    log('-' * 168)

    cases = build_cases()
    nbad = 0
    n_arm = 0
    tot = dict((k, 0) for k in KEYS)
    tot['slowhit'] = 0
    bad_switch = []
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
            seg = kernel_partition(m, bn, k)
            sumnq = sum(b - a for a, b in seg)
            okE = eligible(c, bn)
            s = sim(c, bn)
            note = ''
            ok = True
            if rAB != 'OK':
                ok = False
                bad_switch.append('%s/bn%d B!=A' % (name, bn))
            if rAG != 'OK':
                ok = False
                note += ' A!=G[%s]' % rAG
            if hit + fb + skip != bn:
                ok = False
                note += ' 核账 hit+fb+skip!=bn'
            if sumnq != m:
                ok = False
                note += ' Σnq!=m'
            if okE:
                n_arm += 1
                if rBG != 'OK':
                    ok = False
                    note += ' B!=G[%s]' % rBG
                if fb != 0:
                    ok = False
                    note += ' fb=%d' % fb
                if hit != bn - skip:
                    ok = False
                    note += ' hit=%d/%d' % (hit, bn - skip)
                if stB.get('q', -1) != sumnq:
                    ok = False
                    note += ' q!=Σnq'
                for key in KEYS:
                    if stB.get(key, -1) != s[key]:
                        ok = False
                        note += ' %s=%d/%d' % (key, stB.get(key, -1), s[key])
                for key in KEYS:
                    tot[key] += s[key]
                tot['slowhit'] += s['slowhit']
            if not ok:
                nbad += 1
            log('%-24s %-3d %-5d %-4d %-3d %-5s %-5s %-5s %-13s %-12s %-13s %-19s %-13s%s'
                % (name, k, n, m, bn, rBG if okE else '-', rAG, rAB,
                   '%d/%d/%d' % (hit, fb, skip),
                   '%d/%d' % (stB.get('m1grp', 0), stB.get('m1lane', 0)),
                   '%d/%d/%d' % (stB.get('q', 0), stB.get('fastq', 0), stB.get('slowq', 0)),
                   '%d/%d/%d' % (stB.get('m2chunk', 0), stB.get('m2selv', 0), stB.get('m2nh', 0)),
                   '%d/%d/%d' % (stB.get('m2vec', 0), stB.get('m2tail', 0),
                                 stB.get('m2vec', 0) + stB.get('m2tail', 0)),
                   note))

    log('')
    log('---- (3) 汇总 ----')
    log('  臂内用例-runs = %d；m1grp=%d 批（铺 %d lane）；fastq=%d / slowq=%d（慢路填满 %d）'
        % (n_arm, tot['m1grp'], tot['m1lane'], tot['fastq'], tot['slowq'], tot['slowhit']))
    log('  慢路块 = %d；命中 %d（截断后 %d）；批量写 %d + 尾巴 %d == %d : %s'
        % (tot['m2chunk'], tot['m2selv'], tot['m2nh'], tot['m2vec'], tot['m2tail'],
           tot['m2vec'] + tot['m2tail'],
           'OK' if tot['m2vec'] + tot['m2tail'] == tot['m2nh'] else '[X]'))
    if bad_switch:
        log('  B!=A 共 %d 条：%s' % (len(bad_switch), '; '.join(bad_switch[:6])))

    inv_ok = (tot['m2vec'] + tot['m2tail'] == tot['m2nh'])
    run_ok = (tot['m1grp'] > 0 and tot['fastq'] > 0 and tot['slowq'] > 0
              and tot['m2vec'] > 0 and tot['m2tail'] > 0)
    if nbad == 0 and st_ok and inv_ok and run_ok and not bad_switch:
        log('RESULT: PASS   （B≡G 且 B≡A 且 A≡G；臂内 fb==0 且 hit==bn-skip；hit+fb+skip==bn、'
            'Σnq==m、q==Σnq；M1/M2 十个插桩计数逐例 == 独立模型；m2vec+m2tail==m2nh；'
            '折叠批/512 快窗/慢路/批量写/尾巴五条机制全部真跑过）')
        return done(0)
    if nbad == 0 and not st_ok:
        log('RESULT: FAIL   （静态红线不合格）')
        return done(1)
    if nbad == 0 and not run_ok:
        log('RESULT: FAIL   （有机制一次都没兑现：本包未被验证）')
        return done(1)
    if nbad == 0 and not inv_ok:
        log('RESULT: FAIL   （m2vec+m2tail != m2nh：命中槽账不平）')
        return done(1)
    log('RESULT: FAIL   (%d 条不合格)' % nbad)
    return done(1)


if __name__ == '__main__':
    sys.exit(main())
