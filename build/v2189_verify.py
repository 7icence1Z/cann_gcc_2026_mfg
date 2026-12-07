# -*- coding: utf-8 -*-
"""v2189-host-qabstar 的**专属门禁**（host-only 单变量包）。

## 这个包改了什么（唯一变量）

`op_host/radius.cpp` 的 `bstar` 计算块（L239-250，`if (!wide_axis)` 内）：
父包 `nq0 = ceil(m/cap)` 直接算 `bstar = ceil(m/nq0)`；本包先把 `nq0` 向上对齐到
kernel 入口的 `qa = (k%4==0)?1:((k%2==0)?2:4)`（`op_kernel/radius.cpp` L5624-5625），
再算 `bstar`。kernel / `radius_tiling.h` / `tiling_key_radius.h` **逐字节未动**。

## 为什么必须另建门禁（既有五道门对本变量零覆盖）

1. 所有冻结门禁（`_suite_vec` / `_suite_seg` / `_suite_cells`）都跑 **bn=1**；
   本变量只改 host 下发的 `blockDim` ⇒ 它们看到的分区永远是 `q0=0,q1=m`，
   **新分支一次不跑**（AGENTS 第 20 条）。
2. `_suite_*` 不驱动 host TilingFunc ⇒ `cap / nq0 / bstar` 这条链没有任何执行证据。
3. 判题机 c2/c8 的 `m > 20` 是已测事实（AGENTS §0.3 ④）⇒ `m=28` 档的
   `qa=4` 对齐必须逐位验证，不能靠"看起来对"。

## 本脚本四层

* **L1 形式化对拍**（纯模型，便宜）：把 host 的 `block_dim` 链与 kernel 入口的
  `q0/q1/qa/okEnt/nq` 链各写一份，覆盖 `m ∈ {1,2,7,15,20,28,32,44,64,75,160}` ×
  `k ∈ {1,3,5,6,7,8,12,16,32}` 的**全 99 组合**，每条再轮转 `bx/by`、`fp16/fp32`、`D=2/3`。
  判据：`Σnq == m`、逐核 `nq > 0`（零空转）、`q0/q1` 严格首尾相接 `[0,m)`（无越界/无漏查）。
  另含题目给的 12 行边界表（m=75/k=32、m=75/k=5、m=28/k=5,6,7,9,10、m=64/k=5,7、m=1..3）。
* **L1b 边界表**：题目预登记的 7 条 `(nq0,bstar,bn)` 逐位断言。
* **L1c 穷举**：`m=1..4096 × k=1..64`（跳过 `wide_axis`）逐形状验「零空转 / `Σnq==m` /
  首尾相接」；`m>511` 时 `fastOK` 的 `spin!=0` 闸关掉薄入口，按 `Process()` 的 raw 分区验。
* **L2 真实 `RadiusSmallDirect` A/B**（编译驱动，慢）：用冻结的
  `build/research/2dtile/{shim2dt.h,drv.cpp}` + `tools/radius_hostsim.py` 抽核，
  在**驱动里逐条复刻**生产入口（`radius.cpp` L5647-5730 的 `qa` 对齐 / `okEnt` /
  `nq<=0 return` / 薄路调用），分别编出
    - `A`  = v2136 标量链（golden，不给 `RADIUS_HAVE_VEC`）
    - `B36`= v2136 包（薄路径）
    - `B89`= v2189 包（薄路径）
  对每条用例：`B36 @ bn(v2136)` vs `B89 @ bn(v2189)` 逐字节比；再在
  `bn ∈ {7,14,19,20}` 上逐一 A/B；同时要求 `A == B89`（golden 语义不变）。
  并解析驱动 `CORE` 行：`Σnq==m`、每核 `nq>0`、`thin==1`（新分支真跑）。
* **L3 ms 四格不动**：`wide_axis`（`n>=8192 || m*k>=65536`）四条代表形状上
  `blockdim(v2189) == blockdim(v2136)` 逐位相同。

## 用法

    python -X utf8 -B build/v2189_verify.py            # 全跑
    python -X utf8 -B build/v2189_verify.py --no-ab    # 只跑 L1+L3（不编译）
    python -X utf8 -B build/v2189_verify.py --no-sweep # 跳过 L1c 穷举（省几十秒）
    python -X utf8 -B build/v2189_verify.py -v         # 打逐核表

判据：`RESULT: PASS`。任何覆盖/空转/越界/`A!=B`/thin 未全兑现/ms 变动 ⇒ FAIL。
"""
import hashlib
import importlib.util
import io
import os
import subprocess
import sys
import zlib

import numpy as np

sys.stdout.reconfigure(encoding='utf-8')

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')
PKG = 'v2189-host-qabstar'
BASE = 'v2136-c2-thin-unlock'
PKG_DIR = os.path.join(ROOT, 'ops', 'radius', PKG)
BASE_DIR = os.path.join(ROOT, 'ops', 'radius', BASE)
KERNEL_B = os.path.join(PKG_DIR, 'op_kernel', 'radius.cpp')
KERNEL_A = os.path.join(BASE_DIR, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL_B), KERNEL_B
assert os.path.isfile(KERNEL_A), KERNEL_A

VERBOSE = '-v' in sys.argv
NO_AB = '--no-ab' in sys.argv
SWEEP = '--no-sweep' not in sys.argv

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, 'research', '2dtile', '_suite_v2189')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

FAIL = []


def ck(cond, msg):
    if not cond:
        FAIL.append(msg)
        print('  [FAIL] %s' % msg)
    return cond


# =====================================================================
# L1：host 侧 block_dim 链（逐行镜像）
# =====================================================================

def qa_of(k):
    """kernel 入口 L5624-5625 的逐字口径（与 fp16/D 无关）。"""
    return 1 if (k & 3) == 0 else (2 if (k & 1) == 0 else 4)


def host_bd(m, k, n, ver, aiv=40):
    """镜像 host TilingFunc L179-247。ver='v2136' 不含 qa 对齐，'v2189' 含。"""
    wide = (n >= 8192) or ((m > 0) and (m * k >= 65536))
    bd = aiv
    if 0 < m < bd:
        bd = m
    if not wide:
        halfm = ((m + 1) if m > 0 else 1) // 2
        cap = halfm if halfm < 20 else 20
        if cap < 1:
            cap = 1
        if (m > 0) and (cap > 0):
            nq0 = (m + cap - 1) // cap
            if ver == 'v2189':
                qa = qa_of(k)
                nq0 = qa * ((nq0 + qa - 1) // qa)
            bstar = (m + nq0 - 1) // nq0
            if (bstar > 0) and (bstar < cap):
                cap = bstar
        if cap < bd:
            bd = cap
        if bd < 1:
            bd = 1
    return bd


def kernel_parts(m, k, bn):
    """镜像 kernel 入口 L5648-5685：raw q0/q1 → (kAli 时) qa 对齐 → nq。"""
    qa = qa_of(k)
    kAli = (k & 7) != 0
    parts = []
    for bid in range(bn):
        r0 = (m * bid) // bn
        r1 = (m * (bid + 1)) // bn
        q0, q1 = r0, r1
        if kAli:
            q0 = ((q0 + qa - 1) // qa) * qa
            q1 = ((q1 + qa - 1) // qa) * qa
            if q1 > m:
                q1 = m
        parts.append((bid, r0, r1, q0, q1, q1 - q0))
    return qa, kAli, parts


def ok_ent(m, k, bn):
    """kernel 入口 okEnt（L5664-5684）；kAli 为假时恒 true。

    另：`fastOK` 要求 `tvSpin == 0`，host `spin = min(m>>9, 24)` ⇒ m>511 根本不进薄路径入口。
    """
    spin = min(m >> 9, 24)
    if spin != 0:
        return False, 'spin=%d (m>511)' % spin
    qa = qa_of(k)
    kAli = (k & 7) != 0
    if not kAli:
        return True, 'k%8==0'
    ze = m * k
    kpad0 = (k + 7) & ~7
    maxNq = (m + bn - 1) // bn + qa
    if (ze & 3) != 0:
        return False, 'ze%%4!=0 (m*k=%d)' % ze
    if maxNq * kpad0 > 1024:
        return False, 'maxNq*kpad8=%d>1024' % (maxNq * kpad0)
    return True, 'ok'


def check_partition(m, k, ver, n, tag):
    """判据：

      * 两包都要求**有效分区**（okEnt ? 对齐分区 : 厚路径 raw 分区）恰好覆盖 [0,m) 一次；
      * v2189 额外要求**零空转** + `Σnq==m` + 首尾相接（这正是本包要证明的）；
      * v2136 只作对照：它有空转核是**已知父包行为**（本包要消掉的就是它），不据此判失败。
    """
    bn = host_bd(m, k, n, ver)
    qa, kAli, parts = kernel_parts(m, k, bn)
    oke, why = ok_ent(m, k, bn)
    if m <= 0:
        return bn, [p[5] for p in parts], oke, why
    ck(len(parts) == bn, '%s m=%d k=%d bn=%d: parts 数 %d != bn' % (tag, m, k, bn, len(parts)))
    # 有效分区
    if oke:
        eff = [(p[3], p[4]) for p in parts]
    else:
        eff = [(p[1], p[2]) for p in parts]
    cov = [0] * m
    bad_range = []
    for (a, b) in eff:
        if a < 0 or b > m or a > b:
            bad_range.append((a, b))
            continue
        for t in range(a, b):
            cov[t] += 1
    ck(not bad_range, '%s m=%d k=%d bn=%d: 越界/逆序区间 %s' % (tag, m, k, bn, bad_range[:3]))
    ck(all(c == 1 for c in cov),
       '%s m=%d k=%d bn=%d: 覆盖不是恰好一次 (0处=%d, 2+处=%d)'
       % (tag, m, k, bn, cov.count(0), sum(1 for c in cov if c > 1)))
    if ver == 'v2189':
        # 生产实际执行的是 eff（okEnt ? 对齐 : 厚路径 raw）⇒ 零空转判在 eff 上
        nqs = [b - a for (a, b) in eff]
        ck(all(x > 0 for x in nqs),
           '%s m=%d k=%d bn=%d: 有空转核 %s（%s）'
           % (tag, m, k, bn, [(i, x) for i, x in enumerate(nqs) if x <= 0][:3],
              '对齐' if oke else 'raw'))
        ck(sum(nqs) == m, '%s m=%d k=%d bn=%d: Σnq=%d != m=%d' % (tag, m, k, bn, sum(nqs), m))
        ck(eff[0][0] == 0, '%s m=%d k=%d bn=%d: 首核 q0=%d != 0' % (tag, m, k, bn, eff[0][0]))
        ck(eff[-1][1] == m, '%s m=%d k=%d bn=%d: 尾核 q1=%d != m' % (tag, m, k, bn, eff[-1][1]))
        for i in range(len(eff) - 1):
            ck(eff[i][1] == eff[i + 1][0],
               '%s m=%d k=%d bn=%d: 核 %d q1=%d != 核 %d q0=%d'
               % (tag, m, k, bn, i, eff[i][1], i + 1, eff[i + 1][0]))
    return bn, [p[5] for p in parts], oke, why


def sweep_model(mmax=4096, kmax=64):
    """穷举 µs 域的 (m,k)：v2189 必须「逐核 nq>0 + Σnq==m + 首尾相接」。

    `wide_axis`（m*k>=65536）不走薄路径入口，跳过。O(Σ bn)，模型级、秒级。
    """
    bad = []
    scanned = 0
    for m in range(1, mmax + 1):
        for k in range(1, kmax + 1):
            if m * k >= 65536:
                continue
            scanned += 1
            bn = host_bd(m, k, 256, 'v2189')
            if m > 511:
                # fastOK 要求 tvSpin==0，而 host 的 spin = min(m>>9,24) ⇒ m>511 不进薄路径入口，
                # kernel 走 Process() 的 raw 分区；此时 bn<=m 保证逐核 nq>=1。
                parts = [(bid, m * bid // bn, m * (bid + 1) // bn,
                          m * bid // bn, m * (bid + 1) // bn,
                          m * (bid + 1) // bn - m * bid // bn) for bid in range(bn)]
            else:
                _, _, parts = kernel_parts(m, k, bn)
            nqs = [p[5] for p in parts]
            ok = (all(x > 0 for x in nqs) and sum(nqs) == m
                  and parts[0][3] == 0 and parts[-1][4] == m
                  and all(parts[i][4] == parts[i + 1][3] for i in range(len(parts) - 1)))
            if not ok:
                bad.append((m, k, bn, nqs))
    return scanned, bad


# =====================================================================
# L1 用例矩阵：m × k 全组合 × 轮转 (bx,by,dt,D)
# =====================================================================

MS = [1, 2, 7, 15, 20, 28, 32, 44, 64, 75, 160]
KS = [1, 3, 5, 6, 7, 8, 12, 16, 32]
ROT = [
    (1, 1, 'f32', 2),
    (4, 4, 'f32', 2),
    (1, 4, 'f16', 2),
    (4, 1, 'f16', 2),
    (1, 1, 'f16', 3),
    (1, 4, 'f32', 3),
    (4, 4, 'f16', 3),
    (1, 1, 'f32', 3),
]


def grid_cases():
    out = []
    i = 0
    for m in MS:
        for k in KS:
            bx, by, dt, nd = ROT[i % len(ROT)]
            i += 1
            out.append((m, k, 256, bx, by, dt, nd))
    return out


# =====================================================================
# L2：真实 RadiusSmallDirect A/B（冻结 2dtile 工具链）
# =====================================================================

SORT_STUB = r'''
namespace AscendC {
template <class T> struct MrgSortSrcList {
    MrgSortSrcList() {}
    MrgSortSrcList(LocalTensor<T>, LocalTensor<T>, LocalTensor<T>, LocalTensor<T>) {}
};
template <class... A> inline void Sort32(A...) {}
template <class T, bool B, class... A>
inline void MrgSort(LocalTensor<T>, MrgSortSrcList<T>, A...) {}
}  // namespace AscendC
'''

HE_OLD = 'MTE3_S = 8 };'
HE_NEW = 'MTE3_S = 8, MTE2_S = 9, S_MTE2 = 10 };'

DRV_OLD = '        RadiusRunRange<DD, FP16>(a);\n    }'
DRV_NEW = (
    '        // [v2189_verify] 生产真实入口 = Process 的 fastOK 支（radius.cpp L5647-5730 逐条复刻）\n'
    '        const int64_t kk_ = (int64_t)a.k;\n'
    '        const int64_t ze_ = E;                       // = m*k，o0 行长度\n'
    '        const bool kAli_ = ((kk_ & 7LL) != 0LL);\n'
    '        const int64_t qa_ = ((kk_ & 3LL) == 0LL) ? 1LL : (((kk_ & 1LL) == 0LL) ? 2LL : 4LL);\n'
    '        const int64_t kpad0_ = (kk_ + 7LL) & ~7LL;\n'
    '        int64_t qq0 = a.q0, qq1 = a.q1;\n'
    '        bool okEnt_ = true;\n'
    '        if (kAli_) {\n'
    '            qq0 = (qq0 + qa_ - 1) & ~(qa_ - 1);\n'
    '            qq1 = (qq1 + qa_ - 1) & ~(qa_ - 1);\n'
    '            if (qq1 > a.m) { qq1 = a.m; }\n'
    '            const int64_t maxNq_ = (a.m + bn - 1) / bn + qa_;\n'
    '            if (((ze_ & 3LL) != 0LL) || (maxNq_ * kpad0_ > 1024LL)) { okEnt_ = false; }\n'
    '        }\n'
    '        if (!okEnt_) { qq0 = a.q0; qq1 = a.q1; }   // 入口已拒 ⇒ 生产用不到对齐后的分区\n'
    '        AscendC::g_n_set = 0; AscendC::g_n_get = 0; AscendC::g_n_vec = 0;\n'
    '        AscendC::g_n_get_gm = 0; AscendC::g_n_gmsk = 0;\n'
    '        bool thinOK = false;\n'
    '        const int64_t nq_ = qq1 - qq0;\n'
    '        if (okEnt_ && nq_ <= 0) {\n'
    '            // 生产 L5686-5691：qa 对齐后本核零槽 ⇒ 直接 return（不写、也不落厚路径）\n'
    '        } else if (okEnt_ && (kAli_ || (nq_ <= 16 && nq_ * kk_ <= 1024))) {\n'
    '            thinOK = RadiusSmallDirect<DD, FP16>(a, qq0, qq1, 0, ze_, 0, ze_, true);\n'
    '            if (!thinOK) { RadiusRunRange<DD, FP16>(a); }   // 生产：薄路自己拒 ⇒ 厚路径覆写\n'
    '        } else {\n'
    '            RadiusRunRange<DD, FP16>(a);                    // 生产：入口不放行 ⇒ 厚路径\n'
    '        }\n'
    '        fprintf(stderr, "CORE bid=%lld q0=%lld q1=%lld r0=%lld r1=%lld thin=%d set=%lld get=%lld vec=%lld gm=%lld gmsk=%lld\\n",\n'
    '                (long long)bid, (long long)qq0, (long long)qq1,\n'
    '                (long long)a.q0, (long long)a.q1, (int)thinOK,\n'
    '                AscendC::g_n_set, AscendC::g_n_get, AscendC::g_n_vec,\n'
    '                AscendC::g_n_get_gm, AscendC::g_n_gmsk);\n'
    '    }')

BIGCAP = 8192
DRV_BIG_DECL = ('#define V2189_BIGCAP ((int64_t)%d)\n'
                'static int64_t v2189_bigbuf[2 * %d + 2 * 64] __attribute__((aligned(64)));\n'
                % (BIGCAP, BIGCAP))

DRV_ALIGN = [
    ('    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);',
     '    if ((2 * E + 2 * PAD) > V2189_BIGCAP) { fprintf(stderr, "BIGBUF overflow\\n"); return; }\n'
     '    int64_t *bp = v2189_bigbuf;                  // [v2189_verify] 64 B 对齐 = 真机前提\n'
     '    for (int64_t z = 0; z < 2 * E + 2 * PAD; ++z) { bp[z] = 424242; }'),
    ('    __gm__ int64_t *o0 = big.data() + PAD;',
     '    __gm__ int64_t *o0 = bp + PAD;'),
    ('        if (big[(size_t)t] != 424242 || big[(size_t)(2 * E + PAD + t)] != 424242) {',
     '        if (bp[(size_t)t] != 424242 || bp[(size_t)(2 * E + PAD + t)] != 424242) {'),
    ('    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = big[(size_t)(PAD + t)]; }',
     '    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = bp[(size_t)(PAD + t)]; }'),
]


def compose(tag, kernel_path, vec, patch_drv):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    assert shim.count(HE_OLD) == 1, 'HardEvent 锚点不唯一: %d' % shim.count(HE_OLD)
    shim = shim.replace(HE_OLD, HE_NEW)

    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    for old, new in DRV_ALIGN:
        assert drv.count(old) == 1, 'drv 对齐锚点不唯一: %d' % drv.count(old)
        drv = drv.replace(old, new)
    drv = DRV_BIG_DECL + drv
    if patch_drv:
        assert drv.count(DRV_OLD) == 1, 'drv 锚点不唯一: %d' % drv.count(DRV_OLD)
        drv = drv.replace(DRV_OLD, DRV_NEW)

    core = ab.SIM.extract_core(kernel_path)
    parts = [
        '// 自动生成，勿手改（build/v2189_verify.py）  tag=%s  %s'
        % (tag, os.path.basename(os.path.dirname(os.path.dirname(kernel_path)))),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        SORT_STUB,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链（不给宏）',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_v2189_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_v2189_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: tag=%s' % tag)
    print('  编译 OK: %s' % os.path.basename(exe))
    return exe


def gate322(bx, by, dt, nd, k, n):
    return ((bx > 1) or (by > 1)) and ((dt == 'f16') or (k >= 64) or (nd >= 3)) and (n < 131072)


def mk_case(name, n, m, d, k, r, ign, half, px, py, dt='f32'):
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
    rng = np.random.default_rng(seed)
    gx = ab.cloud(rng, n, d, half)
    gy = ab.cloud(rng, m, d, half)
    return ab.REF._mk_case(gx, gy, r, k, px, py, ignore_same=bool(ign), dtype=dt)


def parse_cores(err):
    rows = []
    for ln in (err or '').split('\n'):
        if not ln.startswith('CORE '):
            continue
        d = {}
        for it in ln[5:].split():
            kk, v = it.split('=')
            d[kk] = int(v)
        rows.append(d)
    return rows


def run_ab(cases, exes):
    A, B36, B89 = exes
    same_bns = [7, 14, 19, 20]
    print('\n---- L2 真实 RadiusSmallDirect A/B（bn=%s + 各自 host bn）----' % same_bns)
    for (name, n, m, d, k, r, ign, half, px, py, dt) in cases:
        case = mk_case(name, n, m, d, k, r, ign, half, px, py, dt)
        bx = len(px) - 1
        by = len(py) - 1
        g = gate322(bx, by, dt, d, k, n)
        probe, bhead = (0, 1) if g else (1, 0)
        bn36 = host_bd(m, k, n, 'v2136')
        bn89 = host_bd(m, k, n, 'v2189')
        # golden（标量链，bn=1）
        ra, ea = ab.run(A, case, os.path.join(OUTD, '_a.txt'), 1, 0, probe, bhead)
        if ra is None:
            ck(False, '%s: A 列跑崩 %s' % (name, ea[:120]))
            continue
        r36, e36 = ab.run(B36, case, os.path.join(OUTD, '_b36.txt'), bn36, 0, probe, bhead)
        r89, e89 = ab.run(B89, case, os.path.join(OUTD, '_b89.txt'), bn89, 0, probe, bhead)
        ck(r36 is not None and r89 is not None, '%s: B 列跑崩' % name)
        if r36 is None or r89 is None:
            continue
        cmp_gold = ab.cmp_bytes(ra, r89)
        cmp_ab = ab.cmp_bytes(r36, r89)
        ck(cmp_gold == 'OK', '%s: golden(A) != B89 (%s)' % (name, cmp_gold))
        ck(cmp_ab == 'OK', '%s: B36@%d != B89@%d (%s)' % (name, bn36, bn89, cmp_ab))
        rows = parse_cores(e89)
        ck(len(rows) == bn89, '%s: CORE 行 %d != bn89=%d' % (name, len(rows), bn89))
        nqs = [r['q1'] - r['q0'] for r in rows]
        ck(sum(nqs) == m, '%s: Σnq=%d != m=%d' % (name, sum(nqs), m))
        ck(all(x > 0 for x in nqs), '%s: 有空转核 %s' % (name, [x for x in nqs if x <= 0]))
        ck(all(r['thin'] == 1 for r in rows), '%s: 有核未走薄路 %s' %
           (name, [r['bid'] for r in rows if r['thin'] != 1]))
        for i in range(len(rows) - 1):
            ck(rows[i]['q1'] == rows[i + 1]['q0'],
               '%s: 核 %d q1=%d != 核 %d q0=%d' % (name, i, rows[i]['q1'], i + 1, rows[i + 1]['q0']))
        # 与 L1 模型逐核比对（真实编译出的入口 vs 模型）
        _, _, model = kernel_parts(m, k, bn89)
        real = [(r['bid'], r['r0'], r['r1'], r['q0'], r['q1'], r['q1'] - r['q0']) for r in rows]
        ck(model == real, '%s: 真实入口分区 != L1 模型' % name)
        # 同 bn 网格 A/B（v2136 vs v2189 逐字节）
        same = []
        for bn in same_bns:
            if bn > max(bn36, bn89, m):
                same.append('%d:skip' % bn)
                continue
            x36, _ = ab.run(B36, case, os.path.join(OUTD, '_s36.txt'), bn, 0, probe, bhead)
            x89, _ = ab.run(B89, case, os.path.join(OUTD, '_s89.txt'), bn, 0, probe, bhead)
            cc = ab.cmp_bytes(x36, x89)
            ck(cc == 'OK', '%s: bn=%d A/B %s' % (name, bn, cc))
            same.append('%d:%s' % (bn, cc))
        print('  %-26s m=%-3d k=%-2d %-3s D=%d bx=%d by=%d  bn36=%-2d bn89=%-2d  '
              'B36==B89:%s  A==B89:%s  thin=%d/%d  bn[%s]'
              % (name, m, k, dt, d, bx, by, bn36, bn89, cmp_ab, cmp_gold,
                 sum(1 for r in rows if r['thin'] == 1), bn89, ','.join(same)))
        if VERBOSE:
            for r in rows:
                print('     bid=%2d raw=[%2d,%2d) qa=[%2d,%2d) nq=%d thin=%d'
                      % (r['bid'], r['r0'], r['r1'], r['q0'], r['q1'], r['q1'] - r['q0'], r['thin']))


def main():
    print('=' * 104)
    print('[v2189-host-qabstar] host-only 单变量门禁：nq0→qa 对齐 → bstar')
    print('=' * 104)

    # ---------------- 包完整性 ----------------
    print('\n---- L0 包完整性（4 个上传文件）----')
    files = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
             'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
    tot = 0
    md5 = {}
    for rel in files:
        p = os.path.join(PKG_DIR, rel)
        raw = io.open(p, 'rb').read()
        tot += len(raw)
        md5[rel] = hashlib.md5(raw).hexdigest()
        ck(raw.count(b'\r\n') == 0, '%s: CRLF=%d != 0' % (rel, raw.count(b'\r\n')))
        print('  %-32s %7d B  CRLF=%d  md5=%s' % (rel, len(raw), raw.count(b'\r\n'), md5[rel]))
    ck(tot < 390000, '总字节 %d >= 390000' % tot)
    print('  %-32s %7d B  (< 390000: %s)' % ('合计（4 文件）', tot, tot < 390000))
    for rel in files[1:]:
        a = io.open(os.path.join(BASE_DIR, rel), 'rb').read()
        b = io.open(os.path.join(PKG_DIR, rel), 'rb').read()
        ck(a == b, '%s 与 v2136 不逐字节相同（md5 %s vs %s）'
           % (rel, hashlib.md5(a).hexdigest(), hashlib.md5(b).hexdigest()))
        print('  %-32s 与 v2136 逐字节相同: %s' % (rel, a == b))

    # ---------------- L1 ----------------
    print('\n---- L1 host block_dim 链 vs kernel 入口分区（99 组合 + 轮转 bx/by/dt/D）----')
    cases = grid_cases()
    changed = 0
    for (m, k, n, bx, by, dt, nd) in cases:
        bn89, nqs, oke, why = check_partition(m, k, 'v2189', n, 'v2189')
        bn36, _, _, _ = check_partition(m, k, 'v2136', n, 'v2136')
        if bn89 != bn36:
            changed += 1
        if VERBOSE or (m in (28, 75) and k in (5, 6, 32)):
            print('  m=%-3d k=%-2d %-3s D=%d bx=%d by=%d  bn36=%-2d bn89=%-2d  nq=%s  okEnt=%s'
                  % (m, k, dt, nd, bx, by, bn36, bn89, nqs, ('1' if oke else '0(%s)' % why)))
    print('  用例 %d 条；bn 改变的 %d 条；分区判据（零空转 / Σnq==m / 首尾相接）全部通过前缀见上'
          % (len(cases), changed))

    # 边界表（题目给定）
    print('\n---- L1b 预登记边界表（题目给定，逐位断言）----')
    BND = [
        # name, m, k, exp_nq0_v2189, exp_bstar, exp_bn(v2189)
        ('m75-k32(qa1)', 75, 32, 4, 19, 19),
        ('m75-k5(qa4)', 75, 5, 4, 19, 19),
        ('m28-k5(qa4)', 28, 5, 4, 7, 7),
        ('m28-k7(qa4)', 28, 7, 4, 7, 7),
        ('m28-k9(qa4)', 28, 9, 4, 7, 7),
        ('m28-k6(qa2)', 28, 6, 2, 14, 14),
        ('m28-k10(qa2)', 28, 10, 2, 14, 14),
        ('m64-k5(qa4)', 64, 5, 4, 16, 16),
        ('m64-k7(qa4)', 64, 7, 4, 16, 16),
        ('m1-k5(qa4)', 1, 5, 4, 1, 1),
        ('m2-k5(qa4)', 2, 5, 4, 1, 1),
        ('m3-k5(qa4)', 3, 5, 4, 1, 1),
    ]
    for (nm, m, k, exp_nq0, exp_bstar, exp_bn) in BND:
        cap = ((m + 1) // 2) if m > 0 else 1
        cap = min(cap, 20)
        cap = max(cap, 1)
        qa = qa_of(k)
        nq0 = (m + cap - 1) // cap
        nq0 = qa * ((nq0 + qa - 1) // qa)
        bstar = (m + nq0 - 1) // nq0
        if bstar < cap:
            cap = bstar
        bn = min(40, m) if m > 0 else 40
        bn = min(bn, cap)
        bn = max(bn, 1)
        ck((nq0, bstar, bn) == (exp_nq0, exp_bstar, exp_bn),
           '%s: 实得 (nq0,bstar,bn)=(%d,%d,%d) 期望 (%d,%d,%d)'
           % (nm, nq0, bstar, bn, exp_nq0, exp_bstar, exp_bn))
        _, _, parts = kernel_parts(m, k, bn)
        ck(all(p[5] > 0 for p in parts) and sum(p[5] for p in parts) == m,
           '%s: 分区不收口' % nm)
        print('  %-14s qa=%-2d cap=%-2d nq0=%-2d bstar=%-2d bn=%-2d  Σnq=%d  minNq=%d'
              % (nm, qa, cap, nq0, bstar, bn, sum(p[5] for p in parts), min(p[5] for p in parts)))

    # ---------------- L1c 穷举 ----------------
    if SWEEP:
        print('\n---- L1c 穷举 µs 域 (m=1..4096 × k=1..64, 跳过 wide_axis) ----')
        scanned, bad = sweep_model()
        print('  形状 %d 条；不满足（零空转 / Σnq==m / 首尾相接）的 %d 条' % (scanned, len(bad)))
        ck(not bad, '穷举异常 %d 条，前 5: %s' % (len(bad), bad[:5]))

    # ---------------- L3 ----------------
    print('\n---- L3 ms 四格（wide_axis）host block_dim 逐位不变 ----')
    MS4 = [
        ('ms-c3-like', 512, 128, 16384, 'f16', 2),
        ('ms-c4-like', 2048, 128, 16384, 'f32', 3),
        ('ms-c5-like', 4096, 64, 65536, 'f32', 2),
        ('ms-c6-like', 512, 512, 4096, 'f32', 2),
    ]
    for (nm, m, k, n, dt, nd) in MS4:
        b36 = host_bd(m, k, n, 'v2136')
        b89 = host_bd(m, k, n, 'v2189')
        ck(b36 == b89, '%s: block_dim v2136=%d != v2189=%d' % (nm, b36, b89))
        ck(b89 == min(40, m), '%s: block_dim=%d != min(40,m)=%d' % (nm, b89, min(40, m)))
        print('  %-10s n=%-6d m=%-5d k=%-4d %-3s D=%d  bd(v2136)=%-2d bd(v2189)=%-2d  identical=%s'
              % (nm, n, m, k, dt, nd, b36, b89, b36 == b89))

    # ---------------- L2 ----------------
    if NO_AB:
        print('\n---- L2 跳过（--no-ab）----')
    else:
        print('\n---- L2 编译三列（A / B36 / B89）----')
        A = compose('A', KERNEL_A, vec=False, patch_drv=False)
        B36 = compose('B36', KERNEL_A, vec=True, patch_drv=True)
        B89 = compose('B89', KERNEL_B, vec=True, patch_drv=True)
        # (name, n, m, d, k, r, ign, half, px, py, dt)
        #  px/py 显式给 ⇒ bx/by 与形状一起被覆盖；E=m*k 必须 <= BIGCAP/2
        AB_CASES = [
            ('AB01-m28-k5-bn14to7',   256, 28, 2, 5, 100.0, 0, 4, [0, 256], [0, 28], 'f32'),
            ('AB02-m28-k6-unchanged', 256, 28, 2, 6, 100.0, 0, 4, [0, 256], [0, 28], 'f32'),
            ('AB03-m28-k7-bn14to7',   256, 28, 2, 7, 100.0, 0, 4, [0, 256], [0, 28], 'f32'),
            ('AB04-m44-k7-bn15to11',  256, 44, 2, 7, 100.0, 0, 4, [0, 256], [0, 44], 'f32'),
            ('AB05-m20-k9-bn10to5',   256, 20, 2, 9, 100.0, 0, 4, [0, 256], [0, 20], 'f32'),
            ('AB06-m75-k32-bn19',     256, 75, 2, 32, 100.0, 0, 4, [0, 256], [0, 75], 'f32'),
            ('AB07-m32-k5-bn16to8',   256, 32, 2, 5, 100.0, 0, 4, [0, 256], [0, 32], 'f32'),
            ('AB08-m64-k5-bn16-unchanged', 256, 64, 2, 5, 100.0, 0, 4, [0, 256], [0, 64], 'f32'),
            ('AB09-m28-k5-bx4by4',    256, 28, 2, 5, 100.0, 0, 4,
             [0, 64, 128, 192, 256], [0, 7, 14, 21, 28], 'f32'),
            ('AB10-m28-k5-sparse',    320, 28, 2, 5, 6.0, 0, 400, [0, 320], [0, 28], 'f32'),
            ('AB11-m28-k5-D3',        256, 28, 3, 5, 100.0, 0, 4, [0, 256], [0, 28], 'f32'),
            ('AB12-m28-k8-f16-by4',   256, 28, 3, 8, 100.0, 0, 4, [0, 256], [0, 7, 14, 21, 28], 'f16'),
        ]
        run_ab(AB_CASES, (A, B36, B89))

    # ---------------- 汇总 ----------------
    print('\n---- 汇总 ----')
    if FAIL:
        print('  失败项：')
        for b in FAIL[:30]:
            print('    - %s' % b)
    print('')
    print('RESULT: %s   (%d 项失败)' % ('PASS' if not FAIL else 'FAIL', len(FAIL)))
    return 0 if not FAIL else 1


if __name__ == '__main__':
    sys.exit(main())
