# -*- coding: utf-8 -*-
# =====================================================================
# [v2001 私有验证]  只为一件事存在：证明 `RadiusC6XBand`（1D x 分桶 CSR 窄带臂）
#   **真的被走到、真的剪了枝、且逐槽与标量 golden 完全一致**。
#
#   ⚠️ 常设五道门全部跑 `bn = 1`，而本臂在 `bn <= 0` 时 fail-closed（一个字节都不写）
#   ⇒ 五门对它**零覆盖**（AGENTS §9 第 ⑳ 条）。本脚本因此用 `bn = 40`（判题拓扑）
#   驱动真入口 `radius<DT_X, false>()`，并按 `a.bid` 分核记账。
#
#   注入的六个计数器（`g_x_per[bid][k]`）：
#     [0] 进臂核数（= 通过全套 fail-closed 闸、真跑分桶的核数）  ← 应为 40
#     [1] 本核处理的查询数（Σ == m 才算没漏/没重）
#     [2] Σ 扫描带宽（`bOff[bHi+1] - bOff[bLo]`）⇒ avg_len = [2]/[1]
#     [3] Σ 命中数 `nh`（gather 出来的候选个数，未截断）
#     [4] 截断查询数（`nh > k` ⇒ 真的要按 j 升序取前 k 个）
#     [5] 单桶查询数（`bLo == bHi` ⇒ 走"桶内已升序、直接前 k"快路）
#
#   判据（全部必须成立）：
#     · `diff = 0` 且 `miss(unwritten) = 0`（第一契约：逐槽与 golden 相同）
#     · 正常档 `enter == 40`、`Σ[1] == m`（不空炮、不漏查询）
#     · `avg_len < n / 2`（剪枝真的发生；宽带档反例见 `x7`）
#     · `x7`（宽带档）`enter == 0` 且 `diff == 0`（fail-closed 必退回基线，语义不变）
#     · 至少一格 `max_len > 4096`（两段扫描 + 掩码尾字节清零那段真的执行了）
#
# 用法: python -B build\v2001_xband\test_v2001.py [pkg]
# =====================================================================
import importlib.util, io, os, subprocess, sys
sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
OUTD = os.path.dirname(os.path.abspath(__file__))
DRV_DIR = os.path.join(ROOT, 'build', 'v1978_all8')
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2001-c6-xband'
GXX = r'C:\mingw64\bin\g++.exe'
DRV = os.path.join(ROOT, 'build', 'v1994_tb4', 'drv_tb4.cpp')      # 64 B 对齐版驱动

spec = importlib.util.spec_from_file_location('ab', os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py'))
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
REF = ab.REF

KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')

# ---- 用例：name, n, m, d, k, r, half, seed, kind ---------------------
#   kind='cloud' 均匀云（默认）；kind='skew' 自定义偏斜分布（x 强烈堆积 ⇒ 强制 len > 4096）。
CASES = [
    # 稀疏窄带：命中数远小于 k（不截断），带宽约 2 个桶
    ('x1-n512-k7-sparse',   512,  2048, 2,  7,  1.6, 32, 9101, 'cloud'),
    # 中密度：开始截断，带宽约 3 个桶
    ('x2-n4097-k10-med',   4097,  2048, 2, 10,  2.2, 32, 9102, 'cloud'),
    # 中密度 + alN 非 2 的幂（6000 ⇒ alN=6144）
    ('x3-n6000-k15-med',   6000,  2048, 2, 15,  2.6, 32, 9103, 'cloud'),
    # 稠密：强截断（nh ≈ 226/查询），带宽约 6 个桶
    ('x4-n8192-k20-dense', 8192,  2048, 2, 20,  6.0, 32, 9104, 'cloud'),
    # 贴宽带闸（`cloud(half)` 的 x 域是 [-half/2, half/2] ⇒ span = 32；2r = 14.4 < span/2 = 16）：
    ('x5-n8192-k25-edge',  8192,  2048, 2, 25,  7.2, 32, 9105, 'cloud'),
    # 偏斜分布：8000 点挤在 x∈[-1,1.5] 的 3 个桶里 ⇒ len > 4096（两段扫描路径）
    ('x6-n8192-k15-skew',  8192,  2048, 2, 15,  1.0, 32, 9106, 'skew'),
    # 宽带反例：2r = 200 ≫ span/2 ⇒ 本臂 fail-closed，必须由基线臂接管且逐槽正确
    ('x7-wide-fallback',   4097,  2048, 2,  7, 100.0, 4, 9107, 'cloud'),
]


def make_case(name, n, m, d, k, r, half, seed, kind):
    import numpy as np
    rng = np.random.default_rng(seed)
    if kind == 'cloud':
        gx = ab.cloud(rng, n, d, half)
        gy = ab.cloud(rng, m, d, half)
    else:
        # ---- 偏斜：90% 的点挤在原点附近的一个小方块，其余点拉到 x = -30 把 span 撑开。
        #   这样 span ≈ 31.5（桶宽 ≈ 1.0），而 3 个桶里装着 8000 个点 ⇒ 任何"带内"查询
        #   的 len 都 > 4096 ⇒ 扫描必然走两段。命中数也大（小方块内互相都在 r 内）⇒ 截断。
        nblob = 8000
        gx = np.zeros((n, 2), dtype=np.float32)
        gx[:nblob] = (rng.integers(-2, 4, size=(nblob, 2)) * 0.5).astype(np.float32)   # x,y ∈ [-1, 1.5]
        nout = n - nblob
        gx[nblob:, 0] = -30.0
        gx[nblob:, 1] = (rng.integers(-64, 64, size=nout) * 0.5).astype(np.float32)
        gy = np.zeros((m, 2), dtype=np.float32)
        gy[:, 0] = (rng.integers(-2, 4, size=m) * 0.25).astype(np.float32)
        gy[:, 1] = (rng.integers(-2, 4, size=m) * 0.25).astype(np.float32)
    px, py = [0, n], [0, m]
    c = REF._mk_case(gx, gy, r, k, px, py, ignore_same=False, dtype='f32')
    return c


with io.open(os.path.join(ROOT, 'build', 'research', '2dtile', 'shim2dt.h'), encoding='utf-8') as f:
    shim = f.read()
with io.open(KERNEL, encoding='utf-8', newline='') as f:
    ksrc = f.read().replace('HardEvent::MTE2_S', 'HardEvent::MTE2_V')

# ---- 注入（锚点都是本包独有的 ASCII 纯文本）----
inj = [
    # ⓪ 诊断：min/max 归约的**真实值**（证明归约落点读法正确、span 精确）
    ('const float span = maxX - minX;',
     'const float span = maxX - minX;\n'
     '    g_x_minv[(int)a.bid] = minX; g_x_maxv[(int)a.bid] = maxX;\n'
     '    g_x_span[(int)a.bid] = span; g_x_rv[(int)a.bid] = a.r;'),
    # ① 进臂核数：放在全套 fail-closed 闸之后、第一个 UB 写之前
    ('if (!(invStep > 0.0f) || !(invStep < 3.0e37f)) { return false; }',
     'if (!(invStep > 0.0f) || !(invStep < 3.0e37f)) { return false; }\n'
     '    ++g_x_per[(int)a.bid][0];'),
    # ② 每查询：计数 + 扫描带宽
    ('const int32_t len = bOff[bHi + 1] - s0;',
     'const int32_t len = bOff[bHi + 1] - s0;\n'
     '            ++g_x_per[(int)a.bid][1];\n'
     '            g_x_per[(int)a.bid][2] += (long long)len;\n'
     '            if (len > g_x_len_max[(int)a.bid]) { g_x_len_max[(int)a.bid] = len; }'),
    # ③ 命中数 / 截断 / 单桶
    ('                nh = (int32_t)selv;',
     '                nh = (int32_t)selv;\n'
     '                g_x_per[(int)a.bid][3] += (long long)nh;\n'
     '                g_x_per[(int)a.bid][4] += (nh > kk32) ? 1 : 0;\n'
     '                g_x_per[(int)a.bid][5] += (bLo == bHi) ? 1 : 0;'),
]
for old, new in inj:
    assert ksrc.count(old) == 1, ('anchor 不唯一/未找到: %r -> %d' % (old[:48], ksrc.count(old)))
    ksrc = ksrc.replace(old, new)

kpath = os.path.join(OUTD, '_k_%s.cpp' % PKG)
with io.open(kpath, 'w', encoding='utf-8', newline='\n') as f:
    f.write(ksrc)

COUNTERS = r'''
struct XBandDump {
    ~XBandDump() {
        fprintf(stderr, "[XB] per-core: bid enter nq sum_len max_len sum_nh trunc single\n");
        long long e = 0, nq = 0, sl = 0, nh = 0, tr = 0, sg = 0, mx = 0;
        for (int i = 0; i < 128; ++i) {
            if (g_x_per[i][0] == 0 && g_x_per[i][1] == 0) { continue; }
            fprintf(stderr, "[XB] %3d %5lld %5lld %8lld %7d %7lld %6lld %5lld\n", i,
                    g_x_per[i][0], g_x_per[i][1], g_x_per[i][2], g_x_len_max[i],
                    g_x_per[i][3], g_x_per[i][4], g_x_per[i][5]);
            e += g_x_per[i][0]; nq += g_x_per[i][1]; sl += g_x_per[i][2];
            nh += g_x_per[i][3]; tr += g_x_per[i][4]; sg += g_x_per[i][5];
            if (g_x_len_max[i] > mx) { mx = g_x_len_max[i]; }
        }
        fprintf(stderr, "[XB] MINMAX bid0 min=%.6f max=%.6f span=%.6f r=%.6f\n",
                g_x_minv[0], g_x_maxv[0], g_x_span[0], g_x_rv[0]);
        fprintf(stderr, "[XB] SUM enter=%lld nq=%lld sum_len=%lld max_len=%lld sum_nh=%lld trunc=%lld single=%lld\n",
                e, nq, sl, mx, nh, tr, sg);
    }
};
static XBandDump g_x_dump;
'''

tu = os.path.join(OUTD, '_tu_%s.cpp' % PKG)
parts = [ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
         '#ifndef FPGATE_LAND\n#define FPGATE_LAND 8\n#endif',
         shim, 'using namespace AscendC;\n', '#define RADIUS_HAVE_VEC 1\n',
         'static long long g_x_per[128][8];\nstatic int g_x_len_max[128];\n',
         'static float g_x_minv[128], g_x_maxv[128], g_x_span[128], g_x_rv[128];\n',
         f'#include "{kpath.replace(chr(92), "/")}"\n',
         f'#include "{DRV.replace(chr(92), "/")}"\n',
         COUNTERS]
with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
    f.write('\n'.join(parts))
exe = os.path.join(OUTD, '_probe_%s.exe' % PKG)
p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu,
                    '-I', os.path.join(DRV_DIR, 'inc'),
                    '-I', os.path.join(ROOT, 'tools'),
                    '-I', os.path.join(ROOT, 'build', 'research', '2dtile'),
                    '-I', os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel')],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
if p.returncode != 0:
    print(p.stdout, p.stderr)
    sys.exit(1)
print('COMPILE OK')

bad = 0
seen_big = False
for (name, n, m, d, k, r, half, seed, kind) in CASES:
    c = make_case(name, n, m, d, k, r, half, seed, kind)
    cpath = os.path.join(OUTD, '_c_%s.txt' % name)
    opath = os.path.join(OUTD, '_o_%s.txt' % name)
    REF.dump_case(c, cpath)
    p = subprocess.run([exe, cpath, opath, '40', '0', 'A', '0'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    got = REF.load_out(opath) if p.returncode == 0 else None
    exp = REF.golden(c, {'excl': 'attr'})
    hits = int((exp[0] >= 0).sum())
    diff = int((got != exp).sum()) if got is not None else -1
    nz = int((got == -123456789).sum()) if got is not None else -1
    line = ''
    mm_line = ''
    for ln in p.stderr.splitlines():
        if '[XB] SUM ' in ln:
            line = ln.strip()
        if '[XB] MINMAX' in ln:
            mm_line = ln.strip()
    kv = {}
    for tok in line.replace('[XB] SUM ', '').split():
        if '=' in tok:
            a, b = tok.split('=', 1)
            kv[a] = int(b)
    nq = kv.get('nq', -1)
    avg = (kv.get('sum_len', 0) / nq) if nq else 0.0
    ok = (p.returncode == 0 and diff == 0 and nz == 0 and hits > 0)
    want_enter = 0 if name.startswith('x7') else 40
    if kv.get('enter', -1) != want_enter:
        ok = False
    if want_enter == 40:
        if nq != m:
            ok = False
        # 剪枝必须真的发生（除贴闸边的那两格）
        if not name.startswith('x5') and not name.startswith('x6') and avg >= n / 2.0:
            ok = False
    if kv.get('max_len', 0) > 4096:
        seen_big = True
    print('  %-20s kind=%-5s r=%-6.2f hits=%-7d diff=%-4d miss=%-4d rc=%d  avg_len=%.1f (n=%d)  single=%d  %s'
          % (name, kind, r, hits, diff, nz, p.returncode, avg, n, kv.get('single', -1),
             'PASS' if ok else 'FAIL'))
    print('     %s' % line)
    print('     %s' % mm_line)
    if not ok:
        bad += 1

if not seen_big:
    print('  !! 没有任何一格 max_len > 4096 ⇒ 两段扫描路径未被覆盖')
    bad += 1
print('RESULT(test_v2001): %s (%d failed / %d)' % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
sys.exit(0 if bad == 0 else 1)
