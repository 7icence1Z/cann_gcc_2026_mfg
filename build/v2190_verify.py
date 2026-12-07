# -*- coding: utf-8 -*-
"""v2190-us4-dchain 门禁：薄路三机制（距离链 8→4 段 / 毒尾提前 / 常向量上提）。

## 本包是什么

`v2190-us4-gmdirect` 的原定机制①（`GatherMask` **直写**发布行 `cS[rowOff]`）经证明
**不可实现**（详见 `ops/radius/v2190-us4-dchain/NOTES.md` §1：`GatherMask` 的写长 =
popcount(mask) ≤ `nvu`，与行距 `kk8` 无关；`cS` 容量恰好 `tot8 = nq*kk8 ≤ 1024` float，
其后立刻是活缓冲 `qv`，**没有任何 `>= al` 的尾部草稿区** ⇒ 最后一行越界必写进活数据；
且升序压实会把第 `q` 行的 `nvu - kk8` 条溢出灌进后续行 ⇒ 零污染必须每行 `Duplicate`
+ 串行 `PIPE_V`，与"不增加 `PIPE_V`"的前提互斥）。
⇒ 按用户预登记的退路，本包 = **干净版 `dchain`**：只做 `v2149` 的
**机制① `dz` 距离链 8→4 段** + **机制③ 毒尾提前** + **机制④ `qv` 上提**，
**彻底去掉**导致 c2 RE 的机制②（直写 `cS`）与 `v2149` 里的 `segA` 改动（`v2143` 遗产），
`segA` 分支保持 `v2136` 逐字不变。

三条机制都是**纯发射顺序/落点重排**，不改任何 lane 的 IEEE 表达式 ⇒ 期望 `B == B0`
**逐字节**。这是本包最强的证据形态：任何一条不一致都是 bug。

## 三列差分

  `A`  = 父包 kernel + **不给** `RADIUS_HAVE_VEC` ⇒ 整块向量实现编译掉 ⇒ `RadiusScanQuery`
         标量链 = 本机唯一的"题面语义"参照。
  `B0` = 父包 `v2136-c2-thin-unlock` + 生产 `fastOK` 驱动 ⇒ 薄路径（改动前）。
  `B`  = 本包 `v2190-us4-dchain` + 同一驱动 + `-DV2190_PROBE` ⇒ 薄路径（改动后）。

驱动补丁 `DRV_OLD→DRV_NEW` 逐条复刻 `radius.cpp` 生产 `Process` 的 `fastOK` 支
（`k % 8 != 0` 的 `qa` 对齐、容量门、薄路自拒回退）—— 这是历史两次假失败的来源，注释里写明。

## 判据（缺一不可）

  1. 静态红线：4 文件 / `CRLF=0` / 合计 < 399360 B / 3 个非 kernel 文件与父包逐字节相同 /
     差异块全部带 `v2190` 标记 / 禁用构造缺席 / 5 个 `noinline` 与 `SyncAll` 数不变 /
     `uEnd` 逐字不变 / `workspace = 0` / 新增行无 `(float)(<无符号表达式>)`；
  2. 每条用例 `B0 == B`（本包是纯重排 ⇒ 必须逐字节同父包）；
  3. 薄路真跑的用例上 `A == B`（语义，对 `!seg` 与 `seg` 都要求；`thin == 0` 的厚路径
     例外见 §3 注释 —— 那是父包既有悬案，不是本包差异）；
  4. **密集 `H > kk8` 压测**：命中数远大于行距的用例必须占矩阵的显著比例（不只 1 条），
     这是"机制② 若被偷塞进来就会立刻炸"的哨兵；脚本按点云复算 `H` 并断言覆盖；
  5. 机制插桩：`g_v2190_d3/d2/tail/qvh` 在"该跑"的用例上 > 0；
     `DD==3` 上 `d3 > 0 ∧ d2 == 0`，`DD==2` 反之；`Σqvh == m`（薄路核）；
  6. 机制③ 的**静态序**：源码里 `[v2190 · 机制③]` 块必须出现在它所省的那道
     `SetFlag<HardEvent::MTE2_V>` **之前**（③是纯调度改动，差分看不见，只能查序 + 计数）；
  7. 定向变异：`M1`（丢 `z²`，D=3）/ `M2`（丢 `y²`，D=2）/ `M4`（`qv` 未造）——
     判据由点云精确复算（`r` vs `r/√2` 的发布行是否不同 / 是否有命中），
     每条"该咬"都必须咬中 ⇒ 证明差分对 ①④ 有眼力；
  8. 冻结套件 `python -B build\\_suite_vec.py <包名>` 照跑，结果**分两类**记录：
     `_suite_vec` 在本族上编不过（`shim2dt.h` 缺 `Sort32`/`MrgSort(SrcList)`，父包同样编不过）；
     再用**同一份 29 用例**在本脚本的桩注入 TU 上等价执行，要求 `A == B`（且与父包同结果）。

## 用法

    python -X utf8 -B build/v2190_verify.py                 # 全跑（默认 bn ∈ {1,19,20,40}）
    python -X utf8 -B build/v2190_verify.py --static        # 只跑静态红线（秒级）
    python -X utf8 -B build/v2190_verify.py --bn=20         # 只跑指定拓扑
    python -X utf8 -B build/v2190_verify.py --no-mutant     # 省 3 次编译
    python -X utf8 -B build/v2190_verify.py --no-suite      # 跳过 29 用例套件
    python -X utf8 -B build/v2190_verify.py -v              # 打逐核 CORE 行
"""
import ast
import difflib
import hashlib
import importlib.util
import io
import os
import re
import subprocess
import sys
import zlib

import numpy as np

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')

PKG = os.environ.get('V2190_PKG', 'v2190-us4-dchain')
PARENT = 'v2136-c2-thin-unlock'
KERNEL_A = os.path.join(ROOT, 'ops', 'radius', PARENT, 'op_kernel', 'radius.cpp')
KERNEL_B = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL_A), KERNEL_A
assert os.path.isfile(KERNEL_B), KERNEL_B

VERBOSE = '-v' in sys.argv
NO_MUT = '--no-mutant' in sys.argv
NO_SUITE = '--no-suite' in sys.argv
STATIC_ONLY = '--static' in sys.argv
#   判题机 µs 四格 = blockDim 20（c1/c7 实跑 19）；`B` 是机身因变量 ⇒ 低 `B` 档必须一起验。
BNS = [1, 19, 20, 40]
for _a in sys.argv[1:]:
    if _a.startswith('--bn='):
        BNS = [int(x) for x in _a.split('=', 1)[1].split(',') if x.strip()]

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, 'research', '2dtile', '_suite_v2190')
os.makedirs(OUTD, exist_ok=True)
#   `ab2dt` 的用例文件是单一共享路径 ⇒ 按 PID 分文件，避免并行串味（AGENTS §8 第 3 条）。
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

# =============================== 用例矩阵 ===============================
# 每条：(name, n, m, d, k, r, ign, same, half, px, py, dtype)
#   `half` 是 `ab.cloud` 的坐标半宽（0.5 格点）：`half=4` + `r=100` ⇒ **全命中**
#   （H = n ≫ kk8，正是机制② 的杀手区）；`half=400` + `r=6` ⇒ 稀疏（H≈3）。
#   `n % 64 != 0` 的用例专测毒尾（`pfl > 0`）；`k % 8 != 0` 走 `entryFull` 的 `qa` 对齐支。
CASES = [
    # ---- 密集 H ≫ kk8（机制② 哨兵；至少 6 条）----
    ('D1-dense-d2-k8-n2048',      2048,  48, 2,  8, 100.0, 0, 0,   4, [0, 2048], [0, 48], 'f32'),
    ('D2-dense-d3-k16-n1024',     1024,  40, 3, 16, 100.0, 0, 0,   4, [0, 1024], [0, 40], 'f32'),
    ('D3-dense-f16-d2-k8-n1024',  1024,  40, 2,  8, 100.0, 0, 0,   4, [0, 1024], [0, 40], 'f16'),
    ('D4-dense-d3-k32-n1000',     1000,  36, 3, 32, 100.0, 0, 0,   4, [0, 1000], [0, 36], 'f32'),
    ('D5-dense-d2-k64-n640',       640,  32, 2, 64, 100.0, 0, 0,   2, [0, 640],  [0, 32], 'f32'),
    ('D6-dense-f16-d3-k24-n1030', 1030,  32, 3, 24, 100.0, 0, 0,   4, [0, 1030], [0, 32], 'f16'),
    # ---- k % 8 != 0：`entryFull` + `qa` 对齐支 ----
    ('K1-k3-d2-n777',              777,  32, 2,  3,   6.0, 0, 0, 400, [0, 777],  [0, 32], 'f32'),
    ('K2-k5-d3-n999',              999,  32, 3,  5,   6.0, 0, 0, 400, [0, 999],  [0, 32], 'f32'),
    ('K3-k7-d2-dense-n512',        512,  32, 2,  7,  20.0, 0, 0,   4, [0, 512],  [0, 32], 'f32'),
    ('K4-k20-d3-n2047',           2047,  40, 3, 20,   6.0, 0, 0, 400, [0, 2047], [0, 40], 'f32'),
    # ---- 稀疏 / 毒尾（n % 64 != 0）----
    ('S1-sparse-d2-k8-n2048',     2048,  48, 2,  8,   6.0, 0, 0, 400, [0, 2048], [0, 48], 'f32'),
    ('S2-sparse-d3-k8-n100',       100,  32, 3,  8,   6.0, 0, 0, 400, [0, 100],  [0, 32], 'f32'),
    ('S3-sparse-f16-d3-k4-n300',   300,  32, 3,  4,   6.0, 0, 0, 400, [0, 300],  [0, 32], 'f16'),
    ('S4-sparse-d2-k16-n130',      130,  32, 2, 16,   6.0, 0, 0, 400, [0, 130],  [0, 32], 'f32'),
    # ---- 分段：segA（bx>1）与 c8 形（bx==1 ∧ by>1，`seg=false`）----
    ('G1-segA-d2-k8-bx3',         1024,  60, 2,  8,   6.0, 0, 0, 400, [0, 300, 700, 1024], [0, 60], 'f32'),
    ('G2-c8-d2-k16-bx1by3',       1024,  60, 2, 16,   6.0, 0, 0, 400, [0, 1024], [0, 20, 40, 60], 'f32'),
    ('G3-segA-d2-k32-bx2by2',     1024,  60, 2, 32,   6.0, 0, 0, 400, [0, 512, 1024], [0, 30, 60], 'f32'),
    # ---- 退化 / 其它 ----
    ('R0-r0-d2',                   512,  32, 2,  8,   0.0, 0, 0, 400, [0, 512],  [0, 32], 'f32'),
    ('I1-ign-same-d2-k8-n512',     512, 512, 2,  8,   6.0, 1, 1, 400, [0, 512],  [0, 512], 'f32'),
    ('M1-m160-d3-k8-n2048',       2048, 160, 3,  8,   6.0, 0, 0, 400, [0, 2048], [0, 160], 'f32'),
]
IDX = {c[0]: i for i, c in enumerate(CASES)}


def mk_case(name, n, m, d, k, r, ign, same, half, px, py, dt='f32'):
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
    rng = np.random.default_rng(seed)
    gx = ab.cloud(rng, n, d, half)
    if same:
        assert n == m, name
        gy = gx.copy()
    else:
        gy = ab.cloud(rng, m, d, half)
    c = ab.REF._mk_case(gx, gy, r, k, px, py, ignore_same=bool(ign), dtype=dt)
    return c, gx, gy


def hit_rows(gx, gy, r, px, py, k, ign, same, radius=None):
    """按 golden 窗（closed）复算每查询的**真实命中数** H（不截断；只用于覆盖判据）。

    `radius` 给一个替代阈值（如 `r/√2`）时可模拟 `M1/M2` 变异（`Add(d2,d2,d2)` = 距离×2）。
    """
    rr = (r if radius is None else radius)
    m = gy.shape[0]
    bx = len(px) - 1
    out = []
    for q in range(m):
        b = 0
        while (b + 1) < len(py) and py[b + 1] <= q:
            b += 1
        if b >= bx:
            b = bx - 1
        lo, hi = px[b], px[b + 1]
        if lo < hi:
            seg = gx[lo:hi]
            dd = ((seg - gy[q]) ** 2).sum(axis=1)
            hit = dd <= (rr * rr)
            if ign and same:
                if lo <= q < hi:
                    hit[q - lo] = False
            cnt = int(hit.sum())
        else:
            cnt = 0
        out.append(cnt)
    return out


def pub_rows(gx, gy, r, px, py, k, ign, same, radius=None):
    """预测薄路发布行的 `o1`（扫描序前 K 个命中点号，不足补 -1）。

    这是 `M1/M2` 的**精确**咬合判据：变异只改距离 ⇒ 只要"前 K 个命中点号"变了，
    发布行必变（`!seg` 与 `segA` 都是同一份命中集合，只是行序不同）。
    """
    rr = (r if radius is None else radius)
    m = gy.shape[0]
    bx = len(px) - 1
    rows = []
    near = False                                   # 有没有"贴边"点（判据不确定时只记 over）
    for q in range(m):
        b = 0
        while (b + 1) < len(py) and py[b + 1] <= q:
            b += 1
        if b >= bx:
            b = bx - 1
        lo, hi = px[b], px[b + 1]
        row = [-1] * k
        if lo < hi:
            seg = gx[lo:hi]
            dd = ((seg - gy[q]) ** 2).sum(axis=1)
            if ign and same and lo <= q < hi:
                dd[q - lo] = np.float32(np.inf)
            thr = np.float32(rr * rr)
            hit = np.flatnonzero(dd <= thr)
            if hit.size:
                gap = np.abs(dd[hit] - thr).min()
                if gap <= thr * np.float32(1e-3):
                    near = True
            for t, i in enumerate(hit[:k]):
                row[t] = int(lo + i)
        rows.append(row)
    return rows, near


# =============================== 编译器组合 ===============================
#   `shim2dt.h` 没有 `Sort32`/`MrgSortSrcList`/`MrgSort`，而核里 `USE_CSR` 分支有 16 处调用；
#   g++ 15 起是硬错误 ⇒ 只声明不实现（该支不被实例化）。冻结套件在本族上就是卡在这里。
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
# `HardEvent` 桩只到 `MTE3_S`，薄路径 fp32 的 y 就绪用 `MTE2_S` ⇒ 内存里补（不改冻结文件）。
HE_OLD = 'MTE3_S = 8 };'
HE_NEW = 'MTE3_S = 8, MTE2_S = 9, S_MTE2 = 10 };'

#   驱动补丁：把 `RadiusRunRange` 直接调用换成生产 `Process` 的 `fastOK` 支（逐条复刻）。
DRV_OLD = '        RadiusRunRange<DD, FP16>(a);\n    }'
DRV_NEW = (
    '        // [v2190_verify] 生产真实入口 = `Process` 的 fastOK 支（逐条复刻）\n'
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
    '        if (!okEnt_) { qq0 = a.q0; qq1 = a.q1; }\n'
    '        AscendC::g_n_set = 0; AscendC::g_n_get = 0; AscendC::g_n_vec = 0;\n'
    '        AscendC::g_n_get_gm = 0; AscendC::g_n_gmsk = 0;\n'
    '#ifdef V2190_PROBE\n'
    '        const long long q_d3 = g_v2190_d3, q_d2 = g_v2190_d2;\n'
    '        const long long q_tl = g_v2190_tail, q_qv = g_v2190_qvh;\n'
    '#endif\n'
    '        bool thinOK = false;\n'
    '        const int64_t nq_ = qq1 - qq0;\n'
    '        if (okEnt_ && nq_ <= 0) {\n'
    '            // 生产：`qa` 对齐后本核零槽 ⇒ 直接 return（不写、也不落厚路径）\n'
    '        } else if (okEnt_ && (kAli_ || (nq_ <= 16 && nq_ * kk_ <= 1024))) {\n'
    '            thinOK = RadiusSmallDirect<DD, FP16>(a, qq0, qq1, 0, ze_, 0, ze_, true);\n'
    '            if (!thinOK) { RadiusRunRange<DD, FP16>(a); }\n'
    '        } else {\n'
    '            RadiusRunRange<DD, FP16>(a);                    // 入口不放行 ⇒ 厚路径\n'
    '        }\n'
    '        fprintf(stderr, "CORE bid=%lld q0=%lld q1=%lld r0=%lld r1=%lld thin=%d set=%lld get=%lld vec=%lld gm=%lld gmsk=%lld",\n'
    '                (long long)bid, (long long)qq0, (long long)qq1,\n'
    '                (long long)a.q0, (long long)a.q1, (int)thinOK,\n'
    '                AscendC::g_n_set, AscendC::g_n_get, AscendC::g_n_vec,\n'
    '                AscendC::g_n_get_gm, AscendC::g_n_gmsk);\n'
    '#ifdef V2190_PROBE\n'
    '        fprintf(stderr, " v2190d3=%lld v2190d2=%lld tail=%lld qvh=%lld",\n'
    '                g_v2190_d3 - q_d3, g_v2190_d2 - q_d2,\n'
    '                g_v2190_tail - q_tl, g_v2190_qvh - q_qv);\n'
    '#endif\n'
    '        fprintf(stderr, "\\n");\n'
    '    }')

# ============ 三个定向变异（机制③ 是纯调度，没有语义变异，见 §6）============
MUT1 = ('''        if (DD == 3) {
            PipeBarrier<PIPE_V>();
            Add(d2, d2, dz, (uint32_t)tl);
        }''',
        '''        if (DD == 3) {
            PipeBarrier<PIPE_V>();
            Add(d2, d2, d2, (uint32_t)tl);   // [MUTANT M1] 丢掉 z² 项 ⇒ 距离翻倍
        }''')
MUT2 = ('        Add(d2, d2, tt, (uint32_t)tl);',
        '        Add(d2, d2, d2, (uint32_t)tl);   // [MUTANT M2] 丢掉 y² 项 ⇒ 距离翻倍')
MUT4 = ('    for (int64_t q = 0; q < nq; ++q) {\n'
        '        Duplicate(qv[(uint32_t)(q * kk8)], (float)(int32_t)(qs0 + q + 1), (uint32_t)kk8i);\n'
        '    }',
        '    /* [MUTANT M4] qv 未造 ⇒ 魔数链乘到陈旧 `ix` */')
MUTS = [('M1', MUT1), ('M2', MUT2), ('M4', MUT4)]

# ============ 门禁保真补丁：出参基址对齐 + 大缓冲 ============
#   本地 `std::vector<int64_t>::data()` 只有 16 B 对齐 ⇒ 命中入口写回基址自检 ⇒ 静默退回厚路径
#   （历史"薄路全绿其实没跑"的根因之一）。真机 GM 恒 512 B 对齐 ⇒ 本地必须等价成对齐。
BIGCAP = 262144
DRV_BIG_DECL = ('#define V2190_BIGCAP ((int64_t)%d)\n'
                'static int64_t v2190_bigbuf[2 * %d + 2 * 64] __attribute__((aligned(64)));\n'
                % (BIGCAP, BIGCAP))
DRV_ALIGN = [
    ('    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);',
     '    if ((2 * E + 2 * PAD) > V2190_BIGCAP) { fprintf(stderr, "BIGBUF overflow\\n"); return; }\n'
     '    int64_t *bp = v2190_bigbuf;                  // [v2190_verify] 64 B 对齐 = 真机前提\n'
     '    for (int64_t z = 0; z < 2 * E + 2 * PAD; ++z) { bp[z] = 424242; }'),
    ('    __gm__ int64_t *o0 = big.data() + PAD;',
     '    __gm__ int64_t *o0 = bp + PAD;'),
    ('        if (big[(size_t)t] != 424242 || big[(size_t)(2 * E + PAD + t)] != 424242) {',
     '        if (bp[(size_t)t] != 424242 || bp[(size_t)(2 * E + PAD + t)] != 424242) {'),
    ('    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = big[(size_t)(PAD + t)]; }',
     '    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = bp[(size_t)(PAD + t)]; }'),
]


def compose(col, kernel_path, vec, patch_drv, mut=None, probe=False):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    assert shim.count(HE_OLD) == 1, 'HardEvent 锚点不唯一: %d' % shim.count(HE_OLD)
    shim = shim.replace(HE_OLD, HE_NEW)
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    for old, new in DRV_ALIGN:
        assert drv.count(old) == 1, 'drv 对齐锚点不唯一: %d  [%s]' % (drv.count(old), old[:40])
        drv = drv.replace(old, new)
    drv = DRV_BIG_DECL + drv
    if patch_drv:
        assert drv.count(DRV_OLD) == 1, 'drv 锚点不唯一: %d' % drv.count(DRV_OLD)
        drv = drv.replace(DRV_OLD, DRV_NEW)
    core = ab.SIM.extract_core(kernel_path)
    if mut is not None:
        old, new = mut
        assert core.count(old) == 1, '变异锚点不唯一: %d  [%s]' % (core.count(old), old[:50])
        core = core.replace(old, new)
    parts = [
        '// 自动生成，勿手改（build/v2190_verify.py）  col=%s' % col,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        SORT_STUB,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链（不给宏）',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_v2190_%s.cpp' % col)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_v2190_%s.exe' % col)
    extra = ['-DV2190_PROBE'] if probe else []
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w'] + extra + ['-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: col=%s' % col)
    print('  编译 OK: %s' % os.path.basename(exe))
    return exe


# =============================== 小工具 ===============================
def rows_of(raw):
    if raw is None:
        return None, None
    t = raw.split()
    e = int(t[0])
    v = [int(x) for x in t[1:1 + 2 * e]]
    return v[:e], v[e:2 * e]


def flat_of(raw):
    o0, o1 = rows_of(raw)
    return None if o0 is None else list(o0) + list(o1)


def cores_of(err):
    out = []
    for ln in (err or '').split('\n'):
        if ln.startswith('CORE '):
            d = {}
            for it in ln[5:].split():
                kk, vv = it.split('=')
                d[kk] = int(vv)
            out.append(d)
    return out


def first_diff(a, b):
    if a is None or b is None:
        return -1
    lim = min(len(a), len(b))
    return next((t for t in range(lim) if a[t] != b[t]), -2)


def pkg_text(rel):
    return io.open(os.path.join(ROOT, 'ops', 'radius', PKG, rel),
                   encoding='utf-8', newline='').read()


# =============================== §1 静态红线 ===============================
FILES = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']


def static_gates():
    bad = []
    tot = 0
    print('  %-34s %8s %6s  %s' % ('文件', 'bytes', 'CRLF', 'md5'))
    for rel in FILES:
        b = open(os.path.join(ROOT, 'ops', 'radius', PKG, rel), 'rb').read()
        tot += len(b)
        ncrlf = b.count(b'\r\n')
        print('  %-34s %8d %6d  %s' % (rel, len(b), ncrlf, hashlib.md5(b).hexdigest()))
        if ncrlf:
            bad.append('CRLF %s = %d 处（必须 0）' % (rel, ncrlf))
    print('  合计 %d B（红线 < 399360 B = 390 KB）' % tot)
    if tot >= 399360:
        bad.append('包体积 %d B ≥ 390 KB' % tot)
    ok_rel = set(FILES) | {'NOTES.md'}
    extra = []
    for dp, _dn, fn in os.walk(os.path.join(ROOT, 'ops', 'radius', PKG)):
        for f in fn:
            rel = os.path.relpath(os.path.join(dp, f),
                                  os.path.join(ROOT, 'ops', 'radius', PKG)).replace('\\', '/')
            if rel not in ok_rel:
                extra.append(rel)
    if extra:
        bad.append('包内多出非上传面文件: %s' % ','.join(extra[:4]))
    #   host / 两个头文件必须与父包逐字节相同（唯一变量在 kernel）
    same3 = True
    for rel in ('op_host/radius.cpp', 'op_kernel/radius_tiling.h',
                'op_kernel/tiling_key_radius.h'):
        a = open(os.path.join(ROOT, 'ops', 'radius', PARENT, rel), 'rb').read()
        b = open(os.path.join(ROOT, 'ops', 'radius', PKG, rel), 'rb').read()
        if a != b:
            same3 = False
            bad.append('%s 与父包不同（本包不该动它）' % rel)
    print('  host / tiling.h / tiling_key.h 与父包逐字节相同: %s' % same3)
    ka = open(KERNEL_A, encoding='utf-8', newline='').read().split('\n')
    kb = open(KERNEL_B, encoding='utf-8', newline='').read().split('\n')
    hunks = []
    for g in difflib.SequenceMatcher(None, ka, kb).get_grouped_opcodes(3):
        hunks.append((g[0][1] + 1, g[-1][2], g[0][3] + 1, g[-1][4]))
    print('  kernel 行级差异块 = %d 个（父行起 / 本包行起 / 本包行止）：%s'
          % (len(hunks), [(h[0], h[2], h[3]) for h in hunks]))
    for (a0, a1, b0, b1) in hunks:
        seg = '\n'.join(kb[b0 - 1:b1])
        if 'v2190' not in seg:
            bad.append('差异块 L%d-%d（父包 L%d-%d）不含 v2190 标记（改动越界）' % (b0, b1, a0, a1))
    ktxt = '\n'.join(kb)
    #   禁用构造（本仓真机读数换来的）：逐条扫全文件，不只看新增行。
    for pat, why in (('PRINTF', 'PRINTF 禁用'), ('getenv', 'getenv 禁用'),
                     ('std::vector', 'kernel 里禁 STL 容器'),
                     ('Muls<int32_t>', 'Muls<int32_t> 禁用（v365 RE）'),
                     ('Duplicate<int64_t>', 'Duplicate<int64_t> 不支持'),
                     ('Select(', 'Select( 禁用'),
                     ('RoundMode::CAST_FLOOR', 'CAST_FLOOR 禁用'),
                     ('And<int32_t>', 'And<int32_t> 禁用'),
                     ('And<uint8_t>', 'And<uint8_t> 禁用'),
                     ('Or<uint16_t>', 'Or<uint16_t> 禁用')):
        if pat in ktxt:
            bad.append('%s 仍出现在 kernel' % why)
    #   父包既有的 `noinline` / `SyncAll` 数必须逐字不变
    for pat in ('__attribute__((noinline))', 'SyncAll'):
        na = '\n'.join(ka).count(pat)
        nb = ktxt.count(pat)
        print('  `%s` 数 = %d（父包 %d，必须不变）' % (pat, nb, na))
        if na != nb:
            bad.append('`%s` 数 %d ≠ 父包 %d（必须不变）' % (pat, nb, na))
    #   UB 预算：只复用死区（`oRAW`），`uEnd` 必须逐字不变
    #   只比**声明/断言**行（注释里出现 `uEnd` 字样不算改动）
    ea = [l for l in ka if ('uEnd  =' in l or 'uEnd <= 188' in l)]
    eb = [l for l in kb if ('uEnd  =' in l or 'uEnd <= 188' in l)]
    print('  `uEnd` 行：%s' % ('逐字相同' if ea == eb else '⚠️ 变了'))
    if ea != eb:
        bad.append('`uEnd` 变了（本包不许动 UB 预算）')
    host = pkg_text('op_host/radius.cpp')
    ws = ('GetWorkspaceSizes(1)' in host) and ('[0] = 0' in host)
    print('  workspace 恒 0: %s' % ws)
    if not ws:
        bad.append('workspace 未设 0')
    #   AICore 禁 `(float)(<无符号表达式>)`：新增行里凡是 `(float)(` 必须带 `int32_t` 中转
    for (a0, a1, b0, b1) in hunks:
        for ln in kb[b0 - 1:b1]:
            if '(float)(' in ln and 'int32_t' not in ln:
                bad.append('疑似 unsigned→float 强转: %s' % ln.strip()[:60])
    #   ---- 机制② 缺席：`!segA` 压实段必须与父包**逐字相同** ----
    kpar = '\n'.join(ka)
    m0 = 'PipeBarrier<PIPE_V>();                       // 预填 → GatherMask'
    m1 = '// 读 tmpf ⇒ 下一轮 Duplicate 覆写它（WAR）'
    i0 = kpar.find(m0)
    i1 = kpar.find(m1, i0)
    blk = kpar[i0:i1 + len(m1)] if (i0 >= 0 and i1 > i0) else None
    same_block = bool(blk) and (blk in ktxt)
    print('  `!segA` 压实段（`tmpf` 三段发射）与父包逐字相同: %s（%d B 块）'
          % (same_block, len(blk or '')))
    if not same_block:
        bad.append('`!segA` 压实段被改动（机制② 直写 `cS` 疑似被塞回来）')
    if 'GatherMask(cS' in ktxt:
        bad.append('出现 `GatherMask(cS` ⇒ 机制② 直写发布行（证明不可行，禁止）')
    print('  ---- 逐 op 计数（只数**代码**行，剥掉 `//` 注释；父包 → 本包）----')
    #   ⚠️ 必须剥注释：本包的注释里逐字引用了父包形态（`Adds(x) → Mul(x²) …`），
    #      直接数全文字符串会把"注释里提到的 op"算成新增发射。
    ca = '\n'.join(l.split('//')[0] for l in ka)
    cb = '\n'.join(l.split('//')[0] for l in kb)
    for pat in ('GatherMask(', 'Gather(', 'Duplicate(', 'Adds(', 'Mul(', 'Add(',
                'Cast(', 'CompareScalar(', 'PipeBarrier<PIPE_V>',
                'PipeBarrier<PIPE_ALL>', 'SetFlag<', 'WaitFlag<', 'SetValue('):
        na = ca.count(pat)
        nb = cb.count(pat)
        flag = '' if nb <= na else '  ⚠️ +%d' % (nb - na)
        print('    %-24s %4d → %4d%s' % (pat, na, nb, flag))
        if nb > na:
            bad.append('`%s` 计数上升（%d → %d）⇒ 有新增发射，本包只许净减' % (pat, na, nb))
    #   ---- 机制③ 静态序：毒尾块必须在它所省的 `MTE2_V` 之前 ----
    txt = ktxt
    i3 = txt.find('===== [v2190 · 机制③]')
    if i3 < 0:
        bad.append('找不到 [v2190 · 机制③] 标记')
    else:
        iw = txt.find('SetFlag<HardEvent::MTE2_V>(0);', i3)
        ig = txt.find('Gather(c0, raw, ix, 0u, nvu);', i3)
        i_dup = txt.find('Duplicate(c0[pf0], GRID_FAR, pfl0);', i3)
        print('  机制③ 序：Duplicate@%d < SetFlag(MTE2_V)@%d < Gather@%d ⇒ %s'
              % (i_dup, iw, ig, (i_dup >= 0 and i_dup < iw < ig)))
        if not (0 <= i_dup < iw < ig):
            bad.append('机制③ 不在 `MTE2_V` 之前（序错）')
        #   父包那段毒尾必须已经从 else 支消失（否则会双重投毒 / 说明没搬干净）
        if 'const uint32_t pf  = (nvu / 64u) * 64u;' in txt:
            bad.append('父包的旧毒尾块仍在（未搬干净）')
    return bad


# =============================== §2 冻结套件 ===============================
def suite_cases():
    """从冻结脚本里 `ast` 取 29 条用例（不 import：它会 `sys.exit`）。"""
    src = io.open(os.path.join(HERE, '_suite_vec.py'), encoding='utf-8').read()
    tree = ast.parse(src)
    for node in tree.body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], 'id', '') == 'CASES':
            return ast.literal_eval(node.value)
    raise SystemExit('冻结套件里找不到 CASES')


def suite_gate(exA, exB):
    """① 照跑冻结命令并记录（本族编不过，父包同样）；② 用同一份 29 用例在本脚本的桩注入
    TU 上等价执行，要求 `A == B`。返回 (bad, n_ok, n_all)。"""
    bad = []
    print('  ---- ① 冻结命令原样照跑 ----')
    p = subprocess.run([sys.executable, '-B', os.path.join(HERE, '_suite_vec.py'), PKG],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    out = (p.stdout or '') + (p.stderr or '')
    tail = '\n'.join(out.strip().split('\n')[-6:])
    known = ('MrgSort' in out) or ('Sort32' in out)
    print('  rc=%d  本族已知工具链缺口(Sort32/MrgSort)=%s' % (p.returncode, known))
    for ln in tail.split('\n'):
        print('    | %s' % ln)
    if p.returncode == 0:
        print('  ⇒ 冻结套件直接通过（本包未被它编进薄路，见下方说明）')
    elif not known:
        bad.append('冻结套件失败且不是已知的 Sort32/MrgSort 缺口')
    else:
        print('  ⇒ 本族在冻结套件上**结构性编不过**（父包 v2136 逐字同样）；'
              '且该套件只走 `RadiusRunRange`，**根本不进 `RadiusSmallDirect`** ⇒ 对本包改动零覆盖。')
        print('     下面用同一份 29 用例 + 桩注入 TU 做等价执行。')
    print('  ---- ② 29 用例等价执行（桩注入，A=标量链 / B=向量臂）----')
    bad2 = 0
    cases = suite_cases()
    for (name, n, m, d, k, r, dt, ign, same, half) in cases:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half)
        oA = os.path.join(OUTD, 'S.%s.A.txt' % name)
        oB = os.path.join(OUTD, 'S.%s.B.txt' % name)
        rA, eA = ab.run(exA, c, oA, 1)
        rB, eB = ab.run(exB, c, oB, 1)
        if rA is None or rB is None:
            print('  %-24s RUNFAIL A=%s B=%s' % (name, (eA or '')[:40], (eB or '')[:40]))
            bad2 += 1
            continue
        ok = (rA == rB)
        if not ok:
            print('  %-24s A!=B @%d' % (name, first_diff(rA, rB)))
            bad2 += 1
        elif VERBOSE:
            print('  %-24s A==B (%d B)' % (name, len(rA)))
    print('  ⇒ 29 用例：%d/%d 一致' % (len(cases) - bad2, len(cases)))
    if bad2:
        bad.append('29 用例等价执行有 %d 条不一致' % bad2)
    return bad, len(cases) - bad2, len(cases)


# =============================== §3 主流程 ===============================
def main():
    print('== v2190-us4-dchain 门禁：薄路三机制（dz 链 / 毒尾 / qv），机制② 已证明不可行并移除 ==')
    print('   包 = %s   父包 = %s   bn ∈ %s' % (PKG, PARENT, BNS))
    print('\n---- §1 静态红线 ----')
    bad = static_gates()
    for b in bad:
        print('  [静态 FAIL] %s' % b)
    if STATIC_ONLY:
        print('\nRESULT: %s   (%d 项失败)' % ('PASS' if not bad else 'FAIL', len(bad)))
        return 0 if not bad else 1

    print('\n---- §2 编译三列（+ 变异）----')
    exA = compose('A', KERNEL_A, False, False)           # 标量链（golden 参照）
    exB0 = compose('B0', KERNEL_A, True, True)           # 父包薄路径
    exB = compose('B', KERNEL_B, True, True, probe=True)  # 本包薄路径（+ PROBE）
    exM = {}
    if not NO_MUT:
        for tag, mu in MUTS:
            exM[tag] = compose(tag, KERNEL_B, True, True, mut=mu)

    if not NO_SUITE:
        print('\n---- §3 冻结 29 用例套件 ----')
        sb, _ok, _all = suite_gate(exA, exB)
        bad += sb

    #   密集覆盖自检：矩阵里"某查询 H > kk8"的用例数必须够多（机制② 的哨兵）
    dense = []
    for (name, n, m, d, k, r, ign, same, half, px, py, dt) in CASES:
        _c, gx, gy = mk_case(name, n, m, d, k, r, ign, same, half, px, py, dt)
        kk8 = (k + 7) // 8 * 8
        Hs = hit_rows(gx, gy, r, px, py, k, ign, same)
        if max(Hs) > kk8:
            dense.append((name, max(Hs), kk8))
    print('\n---- §4 密集 `H > kk8` 压测覆盖 ----')
    for name, hm, kk8 in dense:
        print('  %-26s H_max=%-5d kk8=%-3d %s' % (name, hm, kk8, '★' if hm >= 8 * kk8 else ''))
    print('  ⇒ 密集用例 %d / %d 条' % (len(dense), len(CASES)))
    if len(dense) < 6:
        bad.append('密集 H>kk8 用例只有 %d 条（< 6）⇒ 机制② 哨兵覆盖不足' % len(dense))
    if not any(hm >= 8 * kk8 for _n, hm, kk8 in dense):
        bad.append('没有"H ≥ 8*kk8"的极端密集用例')

    mech = {'d3': 0, 'd2': 0, 'tail': 0, 'qvh': 0}
    mech_case = {'d3': set(), 'd2': set(), 'tail': set(), 'qvh': set()}
    mut_stat = {t: {'bite': 0, 'need': 0, 'miss': [], 'over': []} for t, _ in MUTS}
    thin_hist = {}
    nrows = 0
    for bn in BNS:
        print('\n---- bn = %d%s ----' % (bn, '（判题 µs 四格拓扑 20 / c1·c7 实跑 19）'
                                        if bn in (19, 20) else ''))
        for (name, n, m, d, k, r, ign, same, half, px, py, dt) in CASES:
            c, gx, gy = mk_case(name, n, m, d, k, r, ign, same, half, px, py, dt)
            outs, errs = {}, {}
            for tag, exe in [('A', exA), ('B0', exB0), ('B', exB)] + list(exM.items()):
                o = os.path.join(OUTD, '%s.bn%d.%s.txt' % (name, bn, tag))
                outs[tag], errs[tag] = ab.run(exe, c, o, bn, 0, 1, 0)
            note = []
            if any(outs[t] is None for t in ('A', 'B0', 'B')):
                print('  %-26s 运行失败 A=%s B0=%s B=%s'
                      % (name, (errs.get('A') or '')[:30], (errs.get('B0') or '')[:30],
                         (errs.get('B') or '')[:30]))
                bad.append('%s bn=%d RUNFAIL' % (name, bn))
                continue
            b0b_ok = (outs['B0'] == outs['B'])
            cores = cores_of(errs.get('B'))
            act = [x for x in cores if x['q1'] > x['q0']]
            thin_act = sum(1 for x in act if x.get('thin', 0))
            sum_nq = sum(x['r1'] - x['r0'] for x in cores)
            if not b0b_ok:
                note.append('B0≠B@%d' % first_diff(outs['B0'], outs['B']))
                bad.append('%s bn=%d B0!=B' % (name, bn))
            #   分区账：`Σnq == m`、各核 `[q0,q1)` 首尾相接
            if not (sum_nq == m and len(cores) > 0):
                note.append('Σnq=%d≠m=%d' % (sum_nq, m))
                bad.append('%s bn=%d NQ' % (name, bn))
            prev, cov_ok = 0, True
            for x in sorted(cores, key=lambda z: z['bid']):
                if x['q0'] != prev:
                    cov_ok = False
                prev = x['q1']
            if prev != m:
                cov_ok = False
            if not cov_ok:
                note.append('COV 断裂')
                bad.append('%s bn=%d COV' % (name, bn))
            #   ---- 语义判据：薄路真跑的用例上必须 `A == B` ----
            #   `thin == 0` 时 `B` 走的是调用方另一条臂（`RadiusRunSegVecF32` 一类），父包那两条
            #   臂对"输出号制"本就不一致（v2149 NOTES §10 的既有悬案）⇒ 只做诊断，不是本包差异。
            ab_ok = (outs['A'] == outs['B'])
            if thin_act > 0:
                if not ab_ok:
                    note.append('A≠B@%d' % first_diff(outs['A'], outs['B']))
                    bad.append('%s bn=%d A!=B（薄路）' % (name, bn))
            else:
                note.append('厚路径(thin=0)%s' % ('' if ab_ok else '·A≠B[父包既有悬案]'))
            thin_hist[(thin_act, len(act) - thin_act)] = \
                thin_hist.get((thin_act, len(act) - thin_act), 0) + 1
            #   ---- 机制计数（只在薄路核上取）----
            if thin_act > 0:
                for x in cores:
                    mech['d3'] += x.get('v2190d3', 0)
                    mech['d2'] += x.get('v2190d2', 0)
                    mech['tail'] += x.get('tail', 0)
                    mech['qvh'] += x.get('qvh', 0)
                    for key in ('d3', 'd2', 'tail', 'qvh'):
                        if x.get('v2190' + key, x.get(key, 0)) > 0:
                            mech_case[key].add(name)
                #   逐核一致性：`DD==3` 只许 d3；`DD==2` 只许 d2；qvh 求和 = 本核 nq
                for x in act:
                    nq_core = x['q1'] - x['q0']
                    if d == 3:
                        if x.get('v2190d3', 0) <= 0 or x.get('v2190d2', 0) != 0:
                            bad.append('%s bn=%d bid=%d DD=3 计数异常 d3=%d d2=%d'
                                       % (name, bn, x['bid'], x.get('v2190d3', -1),
                                          x.get('v2190d2', -1)))
                    else:
                        if x.get('v2190d2', 0) <= 0 or x.get('v2190d3', 0) != 0:
                            bad.append('%s bn=%d bid=%d DD=2 计数异常 d3=%d d2=%d'
                                       % (name, bn, x['bid'], x.get('v2190d3', -1),
                                          x.get('v2190d2', -1)))
                    if x.get('qvh', -1) != nq_core:
                        bad.append('%s bn=%d bid=%d qvh=%d ≠ nq=%d'
                                   % (name, bn, x['bid'], x.get('qvh', -1), nq_core))
                    #   ③ 的可见条件：DD==3 且 `n % 64 != 0` ⇒ `pfl > 0` ⇒ 必发一次
                    if d == 3 and (n % 64) != 0 and x.get('tail', 0) <= 0:
                        bad.append('%s bn=%d bid=%d DD=3/pfl>0 但毒尾计数=0'
                                   % (name, bn, x['bid']))
            #   ---- 变异咬合（判据由点云精确复算，不拍脑袋）----
            Hs = hit_rows(gx, gy, r, px, py, k, ign, same)
            #   `M1/M2` 把 `d2` 变 `2·d2` ⇒ 等价阈值 `r/√2`（幂缩放：平方和×2 在 IEEE 下精确）；
            #   判据 = "前 K 个命中点号"是否变；贴边点存在时判据不表态（只记 over，不算漏）。
            pub_r, near = pub_rows(gx, gy, r, px, py, k, ign, same)
            pub_h, _near2 = pub_rows(gx, gy, r, px, py, k, ign, same,
                                     radius=(r / np.sqrt(2.0) if r > 0 else 0.0))
            predict_changed = (pub_r != pub_h) and not near
            for tag, pred in (('M1', (d == 3) and predict_changed),
                              ('M2', (d == 2) and predict_changed),
                              ('M4', any(h > 0 for h in Hs))):
                if exM.get(tag) is None:
                    continue
                if thin_act == 0:
                    continue                       # 厚路径上这几处代码不执行 ⇒ 无从咬
                bite = (outs.get(tag) is not None) and (outs['B'] != outs[tag])
                if pred:
                    mut_stat[tag]['need'] += 1
                    if bite:
                        mut_stat[tag]['bite'] += 1
                    else:
                        mut_stat[tag]['miss'].append('%s#%d' % (name, bn))
                elif bite:
                    mut_stat[tag]['over'].append('%s#%d' % (name, bn))
            nrows += 1
            print('  %-26s B0==B:%-5s A==B:%-5s thin=%d/%d Σnq=%d/%d %s'
                  % (name, b0b_ok, ab_ok, thin_act, len(act), sum_nq, m, ' '.join(note)))
            if VERBOSE:
                for x in cores:
                    print('       CORE bid=%-3d q=[%d,%d) thin=%d d3=%d d2=%d tail=%d qvh=%d'
                          % (x['bid'], x['q0'], x['q1'], x.get('thin', -1), x.get('v2190d3', -1),
                             x.get('v2190d2', -1), x.get('tail', -1), x.get('qvh', -1)))

    print('\n---- §5 机制插桩汇总 ----')
    print('  Σd3=%d  Σd2=%d  Σtail=%d  Σqvh=%d' %
          (mech['d3'], mech['d2'], mech['tail'], mech['qvh']))
    for key, label in (('d3', '机制① D=3 链'), ('d2', '机制① D=2 链'),
                       ('tail', '机制③ 毒尾提前'), ('qvh', '机制④ qv 上提')):
        if not mech_case[key]:
            bad.append('机制 %s 在全部用例上一次没跑' % label)
        print('  %-16s 跑过的用例 %d 条' % (label, len(mech_case[key])))

    print('\n---- §6 定向变异（①④ 的语义眼力；③ 是纯调度，只有计数+静态序）----')
    need_min = 3 if nrows >= 60 else 2
    for tag, _mu in MUTS:
        st = mut_stat[tag]
        if exM.get(tag) is None:
            print('  %-3s 未编（--no-mutant）' % tag)
            continue
        print('  %-3s 判据要求咬 %d 条，实咬 %d 条%s'
              % (tag, st['need'], st['bite'],
                 ('  漏: %s' % ','.join(st['miss'][:4])) if st['miss'] else ''))
        if st['miss']:
            bad.append('%s 漏咬 %d 条: %s' % (tag, len(st['miss']), ','.join(st['miss'][:4])))
        if st['need'] < need_min:
            bad.append('%s 判据覆盖太小（need=%d < %d）⇒ 差分没眼力' % (tag, st['need'], need_min))
        if st['over']:
            print('      判据未覆盖却咬中（判据偏松，非失败）: %d 条' % len(st['over']))

    print('\n---- 汇总 ----')
    print('  薄路覆盖（(thin核, 厚核) → 用例×bn 数）：%s'
          % ', '.join('%s:%d' % (k2, v) for k2, v in sorted(thin_hist.items(),
                                                            key=lambda z: -z[1])[:8]))
    print('  用例执行 %d 行（%d 条用例 × %d 个 bn）' % (nrows, len(CASES), len(BNS)))
    if bad:
        print('  失败项（%d）：' % len(bad))
        for b in bad[:24]:
            print('    - %s' % b)
    print('')
    print('RESULT: %s   (%d 项失败)' % ('PASS' if not bad else 'FAIL', len(bad)))
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
