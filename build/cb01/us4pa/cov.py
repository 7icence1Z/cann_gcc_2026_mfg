# -*- coding: utf-8 -*-
"""
build/cb01/us4pa/cov.py —— v1380-us4planA 的**判题形状 + 判题拓扑（bn=20/40）**覆盖跑。

为什么必须另建（AGENTS.md §9 红线 ⑳）：
  `_suite_vec` / `_suite_cells` / `_suite_seg` / `v1032_pc` 对**依赖每核工作量 / 核数**的新分支
  零覆盖（前三者全 `bn=1`；`v1032_pc` 虽 `bn=40`，但 8 个用例全走 cells 臂，根本不进 `RadiusGridScan`）。
  本脚本在 §0.3 的判题形状上跑 **A=父包 v940-c2vec / B=本包** 的逐字节对拍（这是唯一能发现语义错的本地手段），
  再用一份**只在本地编译**的插桩副本报出「每 (核,调用) 的 `ok` 计数 / `Σnq` 校验 / 新支路触发次数」。

覆盖的六格（`v940` L1792/L1840/L1857 三个调用点都在本包改动的函数里）：
  c1  D3 fp32 m=75   n=448   k=32 bn=20   （单批，走 L1840）
  c7  D3 fp16 m=75   n=448   k=32 bn=20
  c2  D2 fp32 m=20   n=448   k=32 bn=20   （bx>1 分段，走 L1792）
  c8  D2 fp16 m=20   n=448   k=32 bn=20   （by>1，走 L1857）
  c3  D2 fp16 m=1250 n=16385 k=64 bn=40   （判题实测 h=37 < k）
  c6  D2 fp32 m=512  n=4096  k=16 bn=40   （只验触发与不崩，不报收益：c6 的 m 至今 [UNVERIFIED]）

用法：
  python -B build\\cb01\\us4pa\\cov.py [包名] [--break=shift] [--only=c3,c6]
  负对照 `--break=shift`：把 `Adds(ixi, ixi, nbase-nbasePrev, ntab)` 的平移量打成 0，
  预期 `Adds` 真跑过的用例从 `eq` 变 `DIFF`（本地必须看得见失败，否则这套门禁没有判别力）。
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
PKG = argv[0] if argv else 'v1380-us4planA'
PARENT = 'v940-c2vec'
BREAK = ''
BNOV = 0
ONLY = None
for a in sys.argv[1:]:
    if a.startswith('--bn='):
        BNOV = int(a.split('=', 1)[1])
    elif a.startswith('--break='):
        BREAK = a.split('=', 1)[1]
    elif a.startswith('--only='):
        ONLY = [t.strip() for t in a.split('=', 1)[1].split(',') if t.strip()]

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, '_out')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

KP = os.path.join(ROOT, 'ops', 'radius', PARENT, 'op_kernel', 'radius.cpp')
KB = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
KP_ROB = os.path.join(OUTD, '_kernel_parent.cpp')
KB_ROB = os.path.join(OUTD, '_kernel_child.cpp')
KB_PRB = os.path.join(OUTD, '_kernel_probe.cpp')

# ---------------------------------------------------------------- 插桩（只在本地 shim 下存在）
PROBE_HEAD = r'''
// ===== [us4pa 插桩] 只在本地 hostsim TU 里存在；真机包内不含这些行 =====
#include <cstdio>
#include <cstdlib>
static long long g_pCall = 0;   // RadiusGridScan 被调次数（每核每批一次）
static long long g_pNq   = 0;   // Σ(qs1-qs0)：单批应与 m 相等；分段臂等于 m*bx（逐批重扫）
static long long g_pOk   = 0;   // rowA（新支路闸）为真的调用次数 —— 这就是「每核 ok=0/1」
static long long g_pNew  = 0;   // 真正走新支路的**查询**次数（机制触发次数）
static long long g_pWr   = 0;   // 真正做「整行向量写」的次数（wA > 0）
static long long g_pWslot= 0;   // 向量写落下的槽数合计（int64 槽）
static long long g_pNh   = 0;   // Σ nhA（命中数）—— 用来核对实际密度
static long long g_pNt   = 0;   // Σ ntA（取进 K 的命中数）
static long long g_pSh   = 0;   // ixi 平移次数
static long long g_pAli  = 0;   // 32 B 对齐自检失败次数（== 0 才合格）
static long long g_cBS = 0, g_cK4 = 0, g_cKB = 0, g_cNT = 0, g_cNQ = 0;
static long long g_b1 = 0, g_b2 = 0, g_b3 = 0, g_b4 = 0, g_b5 = 0, g_b6 = 0, g_b7 = 0, g_b8 = 0, g_b9 = 0;
static long long g_cBSf = 0;
static long long g_pRet = 0;    // RadiusGridScan 走到 `return true` 的次数
static long long g_pUbF = 0;    // L1003 `ubEnd > 188 KB` 早退次数
static long long g_pWn = 0;     // 向量写落盘点检次数
static long long g_pWe = 0;     // 点检不一致次数（>0 ⇒ Cast 没写进 sink 缓冲）
struct Us4paDump {
    ~Us4paDump() {
        fprintf(stderr,
                "PROBE call=%lld nqsum=%lld ok=%lld newq=%lld vecw=%lld wslot=%lld "
                "nhsum=%lld ntsum=%lld shift=%lld alignfail=%lld ret=%lld ubfail=%lld "
                "wv=%lld wve=%lld\n",
                g_pCall, g_pNq, g_pOk, g_pNew, g_pWr, g_pWslot,
                g_pNh, g_pNt, g_pSh, g_pAli, g_pRet, g_pUbF, g_pWn, g_pWe);
        fprintf(stderr, "COND bs=%lld k4=%lld kltNB=%lld ntab8=%lld nq2=%lld bsfalse=%lld\n",
                g_cBS, g_cK4, g_cKB, g_cNT, g_cNQ, g_cBSf);
        fprintf(stderr, "BTERM wOK=%lld slot=%lld a0=%lld b0=%lld a1=%lld b1=%lld "
                        "s8=%lld n8=%lld o0=%lld\n",
                g_b1, g_b2, g_b3, g_b4, g_b5, g_b6, g_b7, g_b8, g_b9);
    }
};
static Us4paDump g_us4paDump;
'''


def patch_probe(text):
    """对**本包源码的副本**插桩（不碰 ops/ 下的真源码）。每个锚点必须恰好命中一次。"""
    cur = [text]

    def one(old, new, tag):
        c = cur[0].count(old)
        if c != 1:
            raise SystemExit('插桩锚点 %s 命中 %d 次（要求 1 次）' % (tag, c))
        cur[0] = cur[0].replace(old, new)

    one('        const bool rowA = bs && ((kk & 3) == 0) && (kk <= (int64_t)NB) && (ntab >= 8u) &&\n'
        '                          ((qs1 - qs0) >= 2);',
        '        ++g_pCall; g_pNq += (qs1 - qs0);\n'
        '        const bool rowA = bs && ((kk & 3) == 0) && (kk <= (int64_t)NB) && (ntab >= 8u) &&\n'
        '                          ((qs1 - qs0) >= 2);\n'
        '        if (rowA) { ++g_pOk; }\n'
        '        g_cBS += (bs ? 1 : 0); if (!bs) { ++g_cBSf; }\n'
        '        { const bool t1 = wOK; const bool t2 = (nslot <= (int64_t)WSLOT);\n'
        '          const bool t3 = (a0 <= sbase); const bool t4 = (b0 >= sbase + nslot);\n'
        '          const bool t5 = (a1 <= sbase); const bool t6 = (b1 >= sbase + nslot);\n'
        '          const bool t7 = (((sbase * 8) & 31) == 0);\n'
        '          const bool t8 = (((nslot * 8) & 31) == 0);\n'
        '          const bool t9 = ((reinterpret_cast<uint64_t>(a.o0) & 31u) == 0);\n'
        '          g_b1 += (t1 ? 1 : 0); g_b2 += (t2 ? 1 : 0); g_b3 += (t3 ? 1 : 0);\n'
        '          g_b4 += (t4 ? 1 : 0); g_b5 += (t5 ? 1 : 0); g_b6 += (t6 ? 1 : 0);\n'
        '          g_b7 += (t7 ? 1 : 0); g_b8 += (t8 ? 1 : 0); g_b9 += (t9 ? 1 : 0); }\n'
        '        g_cK4 += (((kk & 3) == 0) ? 1 : 0);\n'
        '        g_cKB += ((kk <= (int64_t)NB) ? 1 : 0);\n'
        '        g_cNT += ((ntab >= 8u) ? 1 : 0);\n'
        '        g_cNQ += (((qs1 - qs0) >= 2) ? 1 : 0);', 'gate')
    one('                        if (nbasePrev != nbase) {\n'
        '                            Adds(ixi, ixi, (int32_t)(nbase - nbasePrev), ntab);',
        '                        if (nbasePrev != nbase) {\n'
        '                            ++g_pSh;\n'
        '                            Adds(ixi, ixi, (int32_t)(nbase - nbasePrev), ntab);', 'shift')
    one('                        uint64_t selvA = 0;',
        '                        ++g_pNew;\n'
        '                        uint64_t selvA = 0;', 'newq')
    one('                        int64_t nhA = (int64_t)selvA;',
        '                        int64_t nhA = (int64_t)selvA;\n'
        '                        g_pNh += nhA;', 'nh')
    one('                            const int64_t wA = (ntA & ~(int64_t)3);',
        '                            const int64_t wA = (ntA & ~(int64_t)3);\n'
        '                            g_pNt += ntA;\n'
        '                            if ((((q * kk) * 8) & 31) != 0 || ((wA * 8) & 31) != 0) { ++g_pAli; }\n'
        '                            if (wA > 0) { ++g_pWr; g_pWslot += wA; }', 'vecw')
    one('    if (ubEnd > (188u * 1024u)) { return false; }',
        '    if (ubEnd > (188u * 1024u)) { ++g_pUbF; return false; }', 'ub')
    # `return true;` + `#endif RADIUS_HAVE_VEC` 在本文件出现多次；`RadiusGridScan` 里那一处是**最先出现**的
    old_ret = '    return true;\n}\n\n#endif  // RADIUS_HAVE_VEC'
    if old_ret not in cur[0]:
        raise SystemExit('插桩锚点 ret 未命中')
    cur[0] = cur[0].replace(old_ret,
                            '    ++g_pRet;\n    return true;\n}\n\n#endif  // RADIUS_HAVE_VEC', 1)
    # 「向量写到底有没有落进 sink 缓冲」自查：Cast 之后、residual 之前回读 u1[rowRel+0]
    one('                            PipeBarrier<PIPE_ALL>();    // V(Cast/GatherMask) 写完 → 标量读 stg（残差槽）',
        '                            PipeBarrier<PIPE_ALL>();    // V(Cast/GatherMask) 写完 → 标量读 stg（残差槽）\n'
        '                            if (wA > 0) { ++g_pWn; if (sk.u1[rowRel].GetValue(0) != '
        '(int64_t)stg.GetValue(0)) { ++g_pWe; } }', 'wverify')
    return cur[0]


def patch_break(text, mode='shift'):
    """负对照。每个模式只改**一个量**，且都是本机制承重的量。"""
    if mode == 'shift':
        old = 'Adds(ixi, ixi, (int32_t)(nbase - nbasePrev), ntab);'
        new = 'Adds(ixi, ixi, (int32_t)0, ntab);'
    elif mode == 'hitoff':
        # 把所有向量写下的命中下标整体 +1 ⇒ 只要向量写真的进了输出，逐字节必不等
        old = 'Cast(sk.u1[rowRel], stg, RoundMode::CAST_NONE, (uint32_t)wA);'
        new = ('Adds(stg, stg, (int32_t)1, (uint32_t)wA);\n'
               '                        Cast(sk.u1[rowRel], stg, RoundMode::CAST_NONE, (uint32_t)wA);')
    elif mode == 'sentinel':
        # 直接把 sink 缓冲第 0 槽改成 -777（标量写，必落 UB）⇒ 若 flush 真的把这批槽搬出去，输出必变
        old = '                            PipeBarrier<PIPE_ALL>();    // V(Cast/GatherMask) 写完 → 标量读 stg（残差槽）'
        new = ('                            if (wA > 0) { sk.u1[rowRel].SetValue(0, (int64_t)(-777)); }\n'
               + old)
    elif mode == 'gmput':
        # 打坏**直接 GM 标量写**（RadiusPut 的 o0 支）—— 若这也不改输出，
        # 说明 bn=40 下输出文件根本不来自内核的 GM 写，A/B 比较在此拓扑上无鉴别力。
        old = '    if (s >= a0 && s < b0) { o0[s] = vi; }'
        new = '    if (s >= a0 && s < b0) { o0[s] = vi + 1000000; }'
    elif mode == 'put':
        # 打坏**父包自己的**标量落槽 `RadiusGridSink::Put`（vj+1）—— 若这都不改输出，
        # 说明 bn=40 下这份输出根本不是 GM 的镜像，A/B 逐字节比较在本拓扑上无鉴别力。
        old = '        u1.SetValue(t, vj);'
        new = '        u1.SetValue(t, vj + 1);'
    elif mode == 'gm':
        # 直接往 GM 的 o1[0] 写 -777（完全绕过 UB sink）⇒ 检验「输出文件到底是不是这两块 GM 的镜像」
        old = '        sk.burst = bs;'
        new = ('        sk.burst = bs;\n'
               '        a.o1[0] = (int64_t)(-777);')
    elif mode == 'preflush':
        # 在 flush 之前直接把 sink 缓冲第 0 槽改成 -777 ⇒ 检验「这批字节到底是不是 flush 搬出去的」
        old = ('        if (sk.burst) {\n'
               '            SetFlag<HardEvent::S_MTE3>(0);      // 标量写 UB 完成 -> MTE3 可读（v372 同位同形）')
        new = ('        if (sk.burst) {\n'
               '            if (nslot > 0) { sk.u1[0].SetValue(0, (int64_t)(-777)); }\n'
               '            SetFlag<HardEvent::S_MTE3>(0);      // 标量写 UB 完成 -> MTE3 可读（v372 同位同形）')
    elif mode == 'novec':
        old = 'const int64_t wA = (ntA & ~(int64_t)3);'
        new = 'const int64_t wA = (int64_t)0;'
    elif mode == 'nocap':
        old = 'int64_t ntA = nhA;'
        new = 'int64_t ntA = nhA;  // 负对照：不夹 K 上界'
    else:
        raise SystemExit('未知 --break=%s（可选 shift / hitoff / novec）' % mode)
    if text.count(old) != 1:
        raise SystemExit('负对照锚点 %s 命中 %d 次' % (mode, text.count(old)))
    return text.replace(old, new)


# ---------------------------------------------------------------- 组装 TU（照 v1032_pc.py 的同款流程）
def compose(kernel_path, tag, extra=''):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    # [2026-11-26 05:1x] 真机上 GM 基址恒 512 B 对齐，而 hostsim 里 `a.o0` 只是 `std::vector<int64_t>`
    # 的堆指针（16 B 对齐）⇒ 父包 L1128 的 `(a.o0 & 31) == 0` 在本地**由 malloc 偶然决定**
    # （c3 某次恰好 32 B 对齐 ⇒ bs=40/40；c1/c2 不在 ⇒ bs=0）。这里把 o0 强制挪到 32 B 边界，
    # 使本地拓扑与真机一致；A/B 两臂用同一份驱动，不影响可比性。
    old_decl = '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);'
    assert drv.count(old_decl) == 1, drv.count(old_decl)
    drv = drv.replace(old_decl,
                      '    std::vector<int64_t> bigraw((size_t)(2 * E + 2 * PAD) + 8, 424242);\n'
                      '    int64_t _sk = (int64_t)(((32u - ((uintptr_t)bigraw.data() & 31u)) & 31u) / 8u);\n'
                      '    int64_t *big = bigraw.data() + _sk;   // 32 B 对齐视图（真机 GM 恒满足）')
    drv = drv.replace('big.data()', '(big - 0)')
    drv = drv.replace('big[(size_t)', 'big[(size_t)')
    core = ab.SIM.extract_core(kernel_path)
    parts = [
        '// 自动生成，勿手改（build/cb01/us4pa/cov.py）  %s  %s' % (PKG, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        extra,
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    import subprocess
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tu)
    print('  编译 OK: %s' % os.path.basename(exe))
    return exe


# ---------------------------------------------------------------- 判题形状集
# (族名, n, m, D, k, dtype, bx, by, bns, 密度模式)
#   密度模式 'r'  = AGENTS 三密度阶梯 r ∈ {0, 0.1, 0.126, 2.0}（每族按 n 反解盒子边长）
#   密度模式 'h'  = 固定盒 L=400、**按目标命中数**反解 r（c3/c6 要的是 h≈37 < k，不是 r 阶梯）
FAM = [
    ('c1', 448,    75,   3, 32, 'f32', 1, 1, (20,), 'r'),
    ('c7', 448,    75,   3, 32, 'f16', 1, 1, (20,), 'r'),
    ('c2', 448,    20,   2, 32, 'f32', 2, 1, (20,), 'r'),
    ('c8', 448,    20,   2, 32, 'f16', 1, 2, (20,), 'r'),
    ('c3', 16385, 1250,  2, 64, 'f16', 1, 1, (40,), 'h'),
    ('c3late', 16385, 1250, 2, 64, 'f16', 1, 1, (40,), 'late'),
    ('c6', 4096,   512,  2, 16, 'f32', 1, 1, (40,), 'h'),
]
RS = [0.0, 0.1, 0.126, 2.0]        # AGENTS：任何候选必须在三密度上 A/B，缺一个不许发炮
HS = [0, 37, 90]                   # c3/c6：0 / 判题实测 h=37 / 稠密对照 h=90
IGNS = [False, True]
BOX = 400.0                        # 'h' 模式的固定盒边长（判题口径 span≈400）
LATEN = 4096                       # 'late'：把命中全逼进**最后一个点块**（nbase>0 ⇒ 平移项变成承重件）


def box_side(D, n, r, ht):
    """'r' 模式：给定 r 与目标命中数 ht，反解均匀盒边长（D=2 面积 / D=3 体积）。"""
    if r <= 0.0 or ht <= 0.0:
        return 1.0
    if D == 2:
        return r * np.sqrt(np.pi * n / ht)
    return r * np.cbrt((4.0 / 3.0) * np.pi * n / ht)


def r_of_h(D, n, ht, L):
    """'h' 模式：固定盒 L，反解出 r。"""
    if ht <= 0.0:
        return 0.0
    if D == 2:
        return L * np.sqrt(ht / (np.pi * n))
    return L * np.cbrt(ht / ((4.0 / 3.0) * np.pi * n))


def make_case(name, n, m, D, k, dt, bx, by, r, ht, L, ign, seed, late=False):
    rng = np.random.default_rng(seed)
    if dt == 'f16':
        # 判题机的 f16 用例要求坐标在 float16 里**逐位可表示**（radius_ref 拒绝写入有损用例）
        r = float(np.float16(r))
    gx = rng.uniform(-L / 2, L / 2, size=(n, D)).astype(np.float32)
    if late:
        # 前 n-LATEN 个点挪到 1e4 远的角落 ⇒ 它们一个都命中不了 ⇒ 全部命中落在**最后一块**
        # （这样 `Adds(ixi, ixi, nbase-nbasePrev, ntab)` 的平移项才真的被输出看见）
        gx[:n - LATEN] += np.float32(1.0e4)
    if dt == 'f16':
        gx = gx.astype(np.float16).astype(np.float32)
    if ign:
        # 自重叠：查询点直接取 x 的前 m 个 ⇒ 必然出现 j == i 的候选（自剔除那个坑）
        gy = gx[:m].copy() if not late else rng.uniform(-L / 2, L / 2, size=(m, D)).astype(np.float32)
        if dt == 'f16' and late:
            gy = gy.astype(np.float16).astype(np.float32)   # [2026-11-26] 晚段也要 f16 逐位可表示
    else:
        gy = rng.uniform(-L / 2, L / 2, size=(m, D)).astype(np.float32)
        if dt == 'f16':
            gy = gy.astype(np.float16).astype(np.float32)
    px = [int(round(n * i / bx)) for i in range(bx + 1)] if bx > 1 else [0, n]
    py = [int(round(m * i / by)) for i in range(by + 1)] if by > 1 else [0, m]
    c = ab.REF._mk_case(gx, gy, r, k, px, py, ignore_same=ign, dtype=dt)
    return (name, c)


def probe_of(err):
    """从 stderr 取出插桩的 PROBE / COND 两行。"""
    d, e_ = None, {}
    for ln in (err or '').split('\n'):
        if ln.startswith('PROBE '):
            d = {}
            for it in ln[6:].split():
                k, v = it.split('=')
                d[k] = int(v)
        elif ln.startswith('BTERM '):
            for it in ln[6:].split():
                k, v = it.split('=')
                e_[k] = int(v)
        elif ln.startswith('COND '):
            for it in ln[5:].split():
                k, v = it.split('=')
                e_[k] = int(v)
    return d, e_


def pfmt(d, e_):
    if not d:
        return '(no PROBE)'
    b = ' BTERM[%d/%d/%d/%d/%d/%d %d/%d/%d]' % (
        e_.get('wOK', -1), e_.get('slot', -1), e_.get('a0', -1),
        e_.get('b0', -1), e_.get('a1', -1), e_.get('b1', -1),
        e_.get('s8', -1), e_.get('n8', -1), e_.get('o0', -1))
    return b + ('%d/%d/%d/%d/%d/%d/%d/%d/%d/%d | ret=%d ub=%d wv=%d/%d bs=%d nq2=%d' % (
        d['call'], d['nqsum'], d['ok'], d['newq'], d['vecw'], d['wslot'],
        d['nhsum'], d['ntsum'], d['shift'], d['alignfail'],
        d.get('ret', -1), d.get('ubfail', -1),
        d.get('wv', -1), d.get('wve', -1),
        e_.get('bs', -1), e_.get('nq2', -1)))


def main():
    # B 臂 = 本包源码（负对照时先打坏同一个量，这样 "A vs B" 才真的在比那个量）
    with io.open(KB, encoding='utf-8') as f:
        bt = f.read()
    pt = patch_probe(bt)
    if BREAK:
        bt = patch_break(bt, BREAK)
        pt = patch_break(pt, BREAK)
        print('  ⚠️ 负对照已生效：--break=%s（B 臂与 P 臂同时打坏）' % BREAK)
    with io.open(KB_ROB, 'w', encoding='utf-8', newline='\n') as f:
        f.write(bt)
    with io.open(KB_PRB, 'w', encoding='utf-8', newline='\n') as f:
        f.write(pt)

    print('== us4pa 判题形状覆盖 · A=%s / B=%s   %s'
          % (PARENT, PKG, ('[负对照 %s]' % BREAK) if BREAK else ''))
    exA = compose(KP, 'A')
    # [2026-11-26 05:2x 修 bug] 原来写的是 `compose(KB, 'B')` —— `KB` 是**包内源文件路径**，
    # 于是 B 臂编译的从来是未打补丁的原包，`_kernel_child.cpp`（含 --break 与插桩）根本没参与编译
    # ⇒ 所有负对照读数恒 `eq`（AGENTS §8.3「与基线逐位相同 = 最危险的读数」的原型）。
    # 改成 `KB_ROB` 后 B 臂才是"打坏后的源码"。
    exB = compose(KB_ROB, 'B')
    exP = compose(KB_PRB, 'P', extra=PROBE_HEAD)

    summary = []
    for (fam, n, m, D, k, dt, bx, by, bns, dmode) in FAM:
        if ONLY and fam not in ONLY:
            continue
        for bn in ((BNOV,) if BNOV else bns):
            print('--- %s  n=%d m=%d D=%d k=%d %s bx=%d by=%d  bn=%d ---'
                  % (fam, n, m, D, k, dt, bx, by, bn))
            print('  %-10s %-5s %-3s | %-5s | %s' % (
                'dens', 'r', 'ign', 'A==B',
                'PROBE(call/nqsum/ok/newq/vecw/wslot/nhsum/ntsum/shift/alifail)'))
            bad = 0
            cells = []
            for ign in IGNS:
                late = (dmode == 'late')
                if dmode == 'r':
                    lens = [('r%s' % r, r, None) for r in RS]
                elif late:
                    lens = [('late%d' % h, None, h) for h in (37,)]
                else:
                    lens = [('h%d' % h, None, h) for h in HS]
                for (lab, r, ht) in lens:
                    if dmode == 'r':
                        ht = (0.0 if r == 0.0 else (0.90 * n if r > 1.0 else 0.15 * n))
                        L = box_side(D, n, r, ht)
                    else:
                        L = BOX
                        r = r_of_h(D, n, ht, L)
                    name = '%s|%s|i%d|bn%d' % (fam, lab, 1 if ign else 0, bn)
                    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
                    _nm, c = make_case(name, n, m, D, k, dt, bx, by, r, ht, L, ign, seed, late)
                    tag = (zlib.crc32(name.encode()) & 0xFFFFFF)
                    oA = os.path.join(OUTD, '%s.%d.A.txt' % (tag, bn))
                    oB = os.path.join(OUTD, '%s.%d.B.txt' % (tag, bn))
                    rA, eA = ab.run(exA, c, oA, bn)
                    rB, eB = ab.run(exB, c, oB, bn)
                    rP, eP = ab.run(exP, c, oB + '.P', bn)
                    okA = 'CRASH' if rA is None else ('eq' if rA == rB else 'DIFF')
                    if okA != 'eq':
                        bad += 1
                    d, e_ = probe_of(eP)
                    s = pfmt(d, e_)
                    print('  %-10s %-5.4g %-3d | %-5s | %s' % (lab, r, 1 if ign else 0, okA, s))
                    if d:
                        cells.append((lab, 1 if ign else 0, d, e_))
            print('  ---- %s bn=%d：%d 个用例不一致 ----' % (fam, bn, bad))
            if cells:
                call = sum(c_[2]['call'] for c_ in cells)
                ok = sum(c_[2]['ok'] for c_ in cells)
                newq = sum(c_[2]['newq'] for c_ in cells)
                vecw = sum(c_[2]['vecw'] for c_ in cells)
                ali = sum(c_[2]['alignfail'] for c_ in cells)
                nq = [c_[2]['nqsum'] for c_ in cells]
                print('  汇总 %s bn=%d：call=%d ok=%d/%d newq=%d vecw=%d alignfail=%d'
                      % (fam, bn, call, ok, call, newq, vecw, ali))
                print('       Σnq 逐用例 = %s（单批应 = m = %d；分段臂 = m*bx = %s）'
                      % (nq, m, m * bx if bx > 1 or by > 1 else m))
                summary.append((fam, bn, call, ok, newq, vecw, nq, ali))
        print('')

    print('== 六格触发汇总（表列：格/调用 / ok / 新支路查询数 / 向量写次数 / 对齐失败）==')
    for (fam, bn, call, ok, newq, vecw, nq, ali) in summary:
        print('  %-3s bn=%-2d  call=%-4d ok=%-4d newq=%-6d vecw=%-6d alignfail=%d'
              % (fam, bn, call, ok, newq, vecw, ali))
    print('')


if __name__ == '__main__':
    main()
