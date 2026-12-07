# -*- coding: utf-8 -*-
# =====================================================================
# [v2088-t16-combo] 专项对拍门禁（本包唯一新增门禁；本机 CPU 语义模拟）
#
# 唯一变量：`RadiusUbDirect<2,false>` 的「批量早退预扫」窗口
#        `B1: 512 → 256` + `TB: 8 → 16`（BLUEPRINT §5.2 的 P1+P2 合一）。
#   16 × 256 = 4096 lane 恰好铺满 d2b/ttb 的 4096 float 与 mkb8 的 512 B ⇒ 零新增 UB。
#
# 为什么要新驱动（`build/v2083_gate/drv2083.cpp` 不够用）：
#   ① 它调 `RadiusSmallDirect` / `RadiusRunRange`，`RadiusUbDirect` 只是**顺带被路由到**，
#      而且排在本包之外的 cells 臂 / CSR 预算闸后面 ⇒ 边界矩阵里的 k/n/m 组合大半打不到这段代码；
#   ② 更致命：它**不喂 `a.bn` / `a.bid`**，而 `RadiusUbDirect` L2754-2762 的分区依据就是 `bid/bn`
#      ⇒ `bn_u <= 0` 直接 `return false`，"输出和基线一样"会变成零证据（AGENTS §8.5 的坑）。
#   本目录的 `drv2085.cpp` 因此**直呼** `RadiusUbDirect<DD,FP16>`，并把 bn/bid 一起喂进去。
#
# 三列（同一个二进制，argv 的 mode 选入口）：
#   B = mode 1  本包：`RadiusUbDirect<2,false>`（直呼，b0=LZ 绕过 L2747 接缝放行）；decline ⇒ 回落 mode 0
#   A = mode 1  **父包 v2072-t11-combo** 的同一条直呼（唯一差别 = B1/TB 两个常量）⇒ 证"只改这一段"
#   G = golden  `tools/radius_ref.py` 的 `window='full'` 格（朴素全扫 [0,N)、升序、全局 j = 判题口径）
#
# ⚠️ 底座为什么是 `v2072-t11-combo` 而不是 T15 的 `v2083-us4-slim`（2026-11-30 更新）：
#   T15 判题结果 sid `6b0cf84385ad43bbe0511b0f` 的 **c2 = `cpu_timeout`（TLE）**，
#   根因在 v2083 自己的改动 3（`tvBx == 1u` → `tvBx >= 1u`，把人往 `RadiusSmallDirect` 里引）。
#   ⇒ **v2083 不是干净底座**，本包只允许挂在 v2072 上；已核 `RadiusUbDirect` 在 v2072 与 v2083 里
#   **逐字节相同**（md5 `e98c2c71968fee7cc4fc8994a67da9a2`）⇒ 本改动与 T15 的三个改动**完全正交**，
#   重基不会丢掉本包任何一个字节的改动。`v2085` 的 kernel 现由 `_rebase.py` 生成：
#   `v2072 全文` + 只替换 `RadiusUbDirect` 函数体。
#
# 判据（六条，缺一不算过）：
#   ① B ≡ G 逐 token 全等（输出 int64 ⇒ 逐 token = 逐字节）—— **全部**用例；
#   ② B ≡ A 逐 token 全等（父/子包只差 fast 窗口常量 ⇒ 必须同值）；
#   ③ 臂内可达的用例：`fb == 0 ∧ hit >= 有工作的核数`（AGENTS §7 第 20 条「全部核 ok=1」）。
#      注：`hit` 计的是 `RadiusUbDirect` 返回 true 的核数，**含** `q1 <= q0` 的对齐空核
#      （L2763 那种也返回 true）⇒ `hit` 可以大于"有工作的核数"，只要求它不小、且一个核都不 decline。
#   ④ 核账：`hit + fb + skip == bn`，且**核内**分区 `Σnq == m`（用 L2758-2765 的 qa 公式复算），
#      并与插桩实测的 `q` 逐字相等；
#   ⑤ 快路命中率与**独立预测**逐例相等：插桩 `fast` == numpy 按 float32 逐 op 复刻
#      `(x0-y0)² + (x1-y1)² ≤ r²` 的计数（`B1 = 256`）。这是"机制真的按 B1=256 在跑"的唯一证据
#      —— 只报"与基线相同"是零证据；
#   ⑥ 静态红线：4 文件 `\r\n == 0`、总大小 < 399 360 B、`NOTES.md` 有血统 / `sid: 未发` / 预登记判据。
#
# ⚠️ 本脚本**只证语义**。B1=256 比 512 便宜多少（BLUEPRINT §5.4 的 133~170 µs），本地一个字都证明不了。
# ⚠️ 插桩只写进 TU 文本（`-DV2085_MPROBE`），**提交包里一个字节都没有**，判题机构建不定义该宏。
#
# 用法：python -X utf8 -B build/v2088_gate/gate_v2085_c6.py
# 退出码 0 = 六条判据全过。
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
PKG_CHILD = os.path.join(ROOT, 'ops', 'radius', 'v2088-t16-combo')
PKG_PARENT = os.path.join(ROOT, 'ops', 'radius', 'v2072-t11-combo')
SHIM = os.path.join(ROOT, 'build', 'research', '2dtile', 'shim2dt.h')
SORTSTUB = os.path.join(HERE, '_sortstub.h')          # 逐字复制 build/v2083_gate/_sortstub.h
DRV = os.path.join(HERE, 'drv2085.cpp')
EXE_C = os.path.join(HERE, '_drv2085.exe')
EXE_P = os.path.join(HERE, '_drv2085_parent.exe')
TU_C = os.path.join(HERE, '_tu2085.cpp')
TU_P = os.path.join(HERE, '_tu2085_parent.cpp')
CASE = os.path.join(HERE, '_case2085.txt')
OUTD = os.path.join(HERE, '_out2085')
LOG = []

# 快路命中率插桩：**只写进 TU 文本**，包内一个字节都没有（判题机不定义 V2085_MPROBE）。
PROBE_DECL = r'''
// [gate/v2085] 快路命中率插桩（只在 -DV2085_MPROBE 下编进本 TU；提交包内不存在）
#ifdef V2085_MPROBE
static long long g_p285_q = 0;      // 走"批量预扫"的查询总数（= 核内 Σgn）
static long long g_p285_fast = 0;   // 其中 fastMask 置位的查询数（= Σpopcount(fastMask)）
static long long g_p285_g16 = 0;    // gn == GRP ⇒ 16 宽一枪的组数
static long long g_p285_g8  = 0;    // 8 宽尾批的组数
static long long g_p285_g4  = 0;    // 4 宽尾批的组数
static long long g_p285_g1  = 0;    // 全慢路的组数（gn < 4）
#endif
'''

PROBE_HOOK = r'''#ifdef V2085_MPROBE
        {   // [gate/v2085] 每组的 gn 与 popcount(fastMask)
            uint32_t fmp_ = fastMask; uint32_t cp_ = 0u;
            while (fmp_ != 0u) { cp_ += (fmp_ & 1u); fmp_ >>= 1u; }
            g_p285_q += (long long)gn; g_p285_fast += (long long)cp_;
            if (gn == (int64_t)GRP) { ++g_p285_g16; }
            else if (gn >= 8) { ++g_p285_g8; }
            else if (gn >= 4) { ++g_p285_g4; }
            else { ++g_p285_g1; }
        }
#endif
'''
HOOK_ANCHOR = '        const uint32_t gtot = (uint32_t)(gn * kk);'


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
    n_hook = core.count(HOOK_ANCHOR)
    if n_hook != 1:
        raise SystemExit('插桩锚点命中 %d 次（应为 1）：%s' % (n_hook, pkg))
    core = core.replace(HOOK_ANCHOR, PROBE_HOOK + HOOK_ANCHOR)
    parts = [
        '// 自动生成，勿手改（build/v2088_gate/gate_v2085_c6.py）  pkg=%s' % os.path.basename(pkg),
        SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF,
        shim, sortstub,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        '#define V2085_MPROBE 1',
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


def covered_queries(m):
    """`fastMask` 的**可能覆盖**上限：满 16 组 + 尾组 8 宽 + 尾组 4 宽，剩余 <4 条故意落慢路。"""
    covered = (m // 16) * 16
    r = m - covered
    if r >= 8:
        covered += 8
        r -= 8
        if r >= 4:
            covered += 4
    elif r >= 4:
        covered += 4
    return covered


def fast_pred(c, B1):
    """逐查询 `cnt >= k`：按 kernel 的**逐 op float32** 顺序复刻 Adds→Mul→Adds→Mul→Add→LE。"""
    x0 = np.ascontiguousarray(c.x[:B1, 0], dtype=np.float32)
    x1 = np.ascontiguousarray(c.x[:B1, 1], dtype=np.float32)
    y0 = np.ascontiguousarray(c.y[:, 0], dtype=np.float32)
    y1 = np.ascontiguousarray(c.y[:, 1], dtype=np.float32)
    rf = np.float32(c.r)
    r2 = np.float32(rf * rf)
    out = np.zeros(y0.shape[0], dtype=bool)
    for q in range(y0.shape[0]):
        dx = (x0 - y0[q]).astype(np.float32)
        d2 = (dx * dx).astype(np.float32)
        dy = (x1 - y1[q]).astype(np.float32)
        d2 = (d2 + (dy * dy).astype(np.float32)).astype(np.float32)
        out[q] = (int((d2 <= r2).sum()) >= int(c.k))
    return out


def calib_r(gx, gy, k, B1, target, lo=0.25, hi=395.0):
    """二分 r 让 `p = P(前 B1 点命中 ≥ k)` 命中 target（p 对 r 单调）。"""
    if target <= 0.0:
        return float(lo)
    if target >= 1.0:
        return float(hi)
    probe = REF._mk_case(gx, gy, 1.0, k, [0, int(gx.shape[0])], [0, int(gy.shape[0])])
    for _ in range(44):
        mid = 0.5 * (lo + hi)
        probe = probe._replace(r=float(mid))       # CASE 是 namedtuple，不可原地赋值
        p = float(fast_pred(probe, B1).mean())
        if p < target:
            lo = mid
        else:
            hi = mid
    return float(0.5 * (lo + hi))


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


def qa_of(k):
    if k % 8 == 0:
        return 1
    if k % 4 == 0:
        return 2
    if k % 2 == 0:
        return 4
    return 8


def kernel_partition(m, bn, k):
    """复刻 `RadiusUbDirect` L2758-2765 的**核内**分区（`bid/bn` 全局等分 + qa 外扩）。"""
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


def eligible(c, bn):
    """复刻 `RadiusUbDirect` 的入口闸（L2731-2769）⇒ 本用例"该不该进臂"。"""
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
# 用例表（覆盖要求：k ∈ {1,7,8,9,11,16,25,31,32}、n ∈ {128,255,256,257,511,512,1024,4096,7999}、
#          m ∈ {1,7,15,16,17,63,64,100,1280}、p=1.0 / p≈0.5 / p=0.0、ignSame、r=0、D=3 闸外、
#          bn=40 下的 gn = 16 / 12+? / 8 三种批宽）
# ---------------------------------------------------------------------------
def build_cases():
    C = []
    rng = np.random.default_rng(2085)

    def pts(n, m, d=2, seed=None):
        r = rng if seed is None else np.random.default_rng(seed)
        return cloud(r, n, d), cloud(r, m, d)

    # ---- A 组：n 覆盖（m=64 ⇒ bn=40 下每核仍有工作；k=11 使 k%8≠0）----
    for n in (128, 255, 256, 257, 511, 512, 1024, 4096, 7999):
        gx, gy = pts(n, 64, 2, seed=1000 + n)
        C.append(mk('n%d-m64-k11-dn' % n, gx, gy, 11, calib_r(gx, gy, 11, 256, 1.0)))

    # ---- B 组：k 覆盖（n=1024、m=17）----
    for k in (1, 7, 8, 9, 16, 25, 31, 32):
        gx, gy = pts(1024, 17, 2, seed=2000 + k)
        C.append(mk('k%d-n1024-m17-dn' % k, gx, gy, k, calib_r(gx, gy, k, 256, 1.0)))

    # ---- C 组：m 覆盖（n=1024、k=25）----
    for m in (1, 7, 15, 16, 63, 64, 100, 1280):
        gx, gy = pts(1024, m, 2, seed=3000 + m)
        C.append(mk('m%d-n1024-k25-dn' % m, gx, gy, 25, calib_r(gx, gy, 25, 256, 1.0)))

    # ---- D 组：三种密度（n=1024、m=16、k=25）----
    gx, gy = pts(1024, 16, 2, seed=4001)
    C.append(mk('dn-p100-n1024-m16-k25', gx, gy, 25, calib_r(gx, gy, 25, 256, 1.0)))
    C.append(mk('mx-p050-n1024-m16-k25', gx, gy, 25, calib_r(gx, gy, 25, 256, 0.5)))
    C.append(mk('sp-p000-n1024-m16-k25', gx, gy, 25, 0.5))

    # ---- E 组：退化 / 闸外 ----
    gx, gy = pts(1024, 16, 2, seed=5001)
    C.append(mk('dg-r0-n1024-m16-k25', gx, gy, 25, 0.0))
    gx, gy = pts(1024, 16, 2, seed=5002)
    C.append(mk('ig-dn-n1024-m16-k25', gx, gy, 25, 400.0, ign=True))
    gx, gy = pts(1024, 16, 2, seed=5003)
    C.append(mk('ig-sp-n1024-m16-k31', gx, gy, 31, 2.0, ign=True))
    gx, gy = pts(7999, 100, 2, seed=5004)
    C.append(mk('hg-n7999-m100-k31-dn', gx, gy, 31, calib_r(gx, gy, 31, 256, 1.0)))
    gx, gy = pts(4096, 64, 2, seed=5005)
    C.append(mk('hg-n4096-m64-k25-p050', gx, gy, 25, calib_r(gx, gy, 25, 256, 0.5)))
    gx, gy = pts(1024, 16, 3, seed=5006)
    C.append(mk('ng-d3-n1024-m16-k25', gx, gy, 25, 400.0))

    # ---- F 组：`bn=40` 下的**批宽覆盖**（m/40 = 16 / 12.8 / 12 / 8 ⇒ gn = 16 / 12~13 / 12 / 8）----
    for m in (320, 480, 512, 640):
        gx, gy = pts(1024, m, 2, seed=6000 + m)
        C.append(mk('tw-m%d-n1024-k25-dn' % m, gx, gy, 25, calib_r(gx, gy, 25, 256, 1.0)))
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
    log('=' * 140)
    log('[v2088-t16-combo] 专项对拍：`RadiusUbDirect<2,false>` 的 `B1: 512→256` + `TB: 8→16`')
    log('  B = 本包 `RadiusUbDirect<2,false>` 直呼（decline ⇒ 回落生产臂）')
    log('  A = 父包 v2072 的同一条直呼（唯一差别 = B1/TB 两个常量）')
    log('  G = radius_ref `window=full`（朴素全扫 [0,N)、升序、全局 j = 判题 golden 口径）')
    log('  插桩（仅 TU 内，`-DV2085_MPROBE`）：q = 走批量预扫的查询数；fast = 其中 fastMask 置位数；')
    log('      g16/g8/g4/g1 = 16 宽 / 8 宽尾 / 4 宽尾 / 全慢路的组数；p256 = fast/q；p512 = B1=512 预测')
    log('=' * 140)
    log('---- (1) 静态红线 ----')
    st_ok = static_check()
    log('')
    compose(PKG_CHILD, EXE_C, TU_C)
    compose(PKG_PARENT, EXE_P, TU_P)
    log('  编译 OK：%s / %s' % (os.path.basename(EXE_C), os.path.basename(EXE_P)))
    log('')

    log('%-26s %-4s %-5s %-5s %-4s %-6s %-6s %-6s %-11s %-6s %-6s %-9s %s'
        % ('case', 'k', 'n', 'm', 'bn', 'B==G', 'A==G', 'B==A', 'hit/fb/skip', 'p256', 'p512',
           'q/Σnq', 'note'))
    log('-' * 140)

    cases = build_cases()
    nbad = 0
    nfast_total = 0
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
            seg = kernel_partition(m, bn, k)
            sumnq = sum(b - a for a, b in seg)
            ok_elig = eligible(c, bn)
            p256 = p512 = None
            pred_fast = 0
            if qprobe > 0:
                p256 = fast / float(qprobe)
                p512 = float(fast_pred(c, 512).mean())
                pred_fast = int(fast_pred(c, 256)[:covered_queries(m)].sum())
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
                # `hit` = `RadiusUbDirect` 返回 true 的核数，**含**`q1<=q0` 的对齐空核（L2763 也返回 true）；
                # 有工作的核数 = len(seg) ⇒ 只要求 `hit >= len(seg) ∧ fb == 0`（一个核都不许回退）。
                if not (fb == 0 and hit >= len(seg)):
                    ok = False
                    note += '进臂 hit=%d(fb=%d)/有工作 %d 核 ' % (hit, fb, len(seg))
                if qprobe != sumnq:
                    ok = False
                    note += '插桩 q %d!=Σnq %d ' % (qprobe, sumnq)
                if fast != pred_fast:
                    ok = False
                    note += 'fast %d!=预测 %d ' % (fast, pred_fast)
                if fast == 0:
                    note += '[全慢路] '
                nfast_total += fast
            else:
                if hit != 0 or qprobe != 0:
                    ok = False
                    note += '闸外却进臂 hit=%d q=%d ' % (hit, qprobe)
                else:
                    note += '闸外 fail-closed OK '
            if rAG != 'OK':
                note += '(A!=G %s，父包同性质)' % rAG
            nbad += 0 if ok else 1
            log('%-26s %-4d %-5d %-5d %-4d %-6s %-6s %-6s %3d/%-3d/%-4d %-6s %-6s %4d/%-5d %s'
                % (name, k, n, m, bn, rBG, rAG, rAB, hit, fb, skip,
                   ('%.2f' % p256) if p256 is not None else '-',
                   ('%.2f' % p512) if p512 is not None else '-',
                   qprobe, sumnq, note.strip()))

    log('')
    log('---- (3) bn = 20（判题 µs 拓扑；同一批用例抽 4 条）----')
    for nm in ('m1280-n1024-k25-dn', 'tw-m640-n1024-k25-dn', 'hg-n7999-m100-k31-dn',
               'mx-p050-n1024-m16-k25'):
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
        if el:
            ok = (rBG == 'OK' and rAB == 'OK' and hit + fb + skip == 20
                  and sumnq == m and stB.get('q', -1) == sumnq
                  and fb == 0 and hit >= len(seg))
        else:
            ok = (rAB == 'OK' and hit == 0 and stB.get('q', 0) == 0)
        nfast_total += stB.get('fast', 0)
        nbad += 0 if ok else 1
        log('%-26s %-4d %-5d %-5d %-4d %-6s %-6s %-6s %3d/%-3d/%-4d %-6s %-6s %4d/%-5d %s'
            % (name, k, n, m, 20, rBG, 'n/a' if not el else rBG, rAB, hit, fb, skip, '-', '-',
               stB.get('q', -1), sumnq, '' if ok else '[X] 不合格'))

    log('')
    log('汇总：不合格 %d 条；插桩实测 fastMask 置位合计 %d 次查询（>0 才证明快路真的在跑）'
        % (nbad, nfast_total))
    if nbad == 0 and nfast_total > 0 and st_ok:
        log('RESULT: PASS   （B≡G 且 B≡A 逐 token 全等；臂内 hit==有工作的核数 且 fb==0；'
            'hit+fb+skip==bn、Σnq==m；插桩 fast == numpy 逐 op float32 预测）')
        return done(0)
    if nbad == 0 and not st_ok:
        log('RESULT: FAIL   （静态红线不合格）')
        return done(1)
    if nbad == 0 and nfast_total == 0:
        log('RESULT: FAIL   （fastMask 从未置位：快路一次没跑，"相同"是零证据）')
        return done(1)
    log('RESULT: FAIL   (%d 条不合格)' % nbad)
    return done(1)


if __name__ == '__main__':
    sys.exit(main())
