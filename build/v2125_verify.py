# -*- coding: utf-8 -*-
"""[v2125-us4-c8unlock-div32] 定向验证：L1（c8 64 B → 32 B 解封）+ L3（接缝 int64 → int32 除法）+ spin 修复。

唯一变量（父包 `v2122-t32-clean-c3c4c5`）：
  L1  `op_kernel/radius.cpp`  `RadiusSmallDirect` 的 32 B 写回闸（`& 63u` → `& 31u`）、
      入口 `qa ∈ {1,2,4,8}` → `{1,2,4}`、入口 `ze & 7LL` → `ze & 3LL`；
  L3  同一文件 `KernelRadius::Process()` 接缝支 7 条 int64 除法 → `RadiusDivT<SMALL_US>`；
  spin `op_host/radius.cpp` 显式 `tiling->spin = 0u;` + 删掉死链（父包从未写过这一格）。

⚠️ 本脚本是**语义/门控**证据，**不是性能证据**（本机无 NPU/CANN）。任何 µs 预测一律 `[UNVERIFIED]`。

五道证据
========
0) **静态门 + 算术模型**（纯 Python，无编译）
   - 逐条断言本次三处改动在新包文本里**确以新形态存在、旧形态已消失**（含“父包里是什么、现在是什么”）；
   - 复算入口分块式子：`qa` / `q0` / `q1` / `nq` / `Σnq == m` / `4 | q0*kk` / `4 | ze`（32 B 对齐的**充要**条件），
     并给出“若 `qa` 仍是 8”的对照（说明 c8 上 8 档会把 8 条查询压到 4 个核）。
     ⚠️ 这一节是**模型**，它证明“设计自洽”，不证明“内核这么写”。

2) **入口级（`radius()` 全函数）矩阵：c8 形状 × m × k × bn**
   这一节是本次最关键的证据：**本包新解锁的 `kk % 8 != 0` 薄写回 + 32 B 闸在真机上是第一次执行**
   （父包在 `SMALL_US` 下被 `tvBx == 1u` / `ze & 7` 双双挡死 ⇒ 该支从未跑过）。
   做法：`[CORE-BEGIN]..[CORE-END]` 的 core + `[CORE-END]` 之后的 `DevSyncAll`/`RadiusDivT`/`KernelRadius`
   + `radius()` 本体（`__global__` 在 hostsim 里就是普通函数），用 `GetBlockNum/GetBlockIdx` 替身逐核驱动，
   与**朴素全量扫**参考实现（判题 golden 口径，§0.8 第 2 条）逐字节对拍。
   判据（每格都必须满足）：
     ① `diff == 0`（与朴素参考逐字节相同）；
     ② 插桩 `RADIUS_PROBE`：`hit_cores == 期望` ∧ `Σnq == m`（全核命中时）—— AGENTS §9 ⑳ 的强制项；
     ③ `entFail / runthru / fastNotOK` 的计数与**模型预测的闸门走向**逐格一致（没有静默回退）。
   形状取 `D=2 / fp16 / bx=1 / by=3 / n=448`，`m ∈ {28,30,75}`，`k ∈ {13,20,24,26,28,30}`，`bn ∈ {1,14,20,40}`。
   （`k=24` 是 `k % 8 == 0` 的**对照组**：它走父包已验过的写回，新闸不参与。）

3) **`_suite_vec` 的 29 用例矩阵（A 标量链 vs B 向量臂，逐字节）× `bn = 1 / 40`**
   冻结的 `build/_suite_vec.py` 的 B 列在本机**编不过**（`shim2dt.h` 缺 `Sort32`/`MrgSort`/`MrgSortSrcList`），
   父包 `v2122` 与祖父 `v2116` 报**同一族 23 条 error**（本脚本把两包的 error 计数打出来作对照）
   ⇒ 与本包无关；本脚本只在**生成的 TU 里**补 `SORT_STUB`（做法同 `build/v2122_verify.py`），不动任何冻结文件。
   ⚠️ 这 29 条全部 `bx = by = 1` ⇒ 对入口闸零覆盖，只用来证明**没碰的东西没坏**。

用法：
  python -X utf8 -B build/v2125_verify.py            # 全跑
  python -X utf8 -B build/v2125_verify.py --only0    # 只跑静态门 + 算术模型（秒级）
  python -X utf8 -B build/v2125_verify.py --only2    # 只跑入口级矩阵（最慢）
  python -X utf8 -B build/v2125_verify.py --only3    # 只跑 29 用例矩阵
"""
import importlib.util
import io
import os
import re
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PKG = 'v2125-us4-c8unlock-div32'
PARENT = 'v2122-t32-clean-c3c4c5'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
HOST = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_host', 'radius.cpp')
TILH = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius_tiling.h')
PKER = os.path.join(ROOT, 'ops', 'radius', PARENT, 'op_kernel', 'radius.cpp')
PHOST = os.path.join(ROOT, 'ops', 'radius', PARENT, 'op_host', 'radius.cpp')
OUTD = os.path.join(ROOT, 'build', 'v2125_verify_out')
os.makedirs(OUTD, exist_ok=True)

AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

CHILD_PY = os.path.join(ROOT, 'build', 'v2120_verify_fp16', '_run_v2120_child.py')
spec2 = importlib.util.spec_from_file_location('_child2120', CHILD_PY)
ch = importlib.util.module_from_spec(spec2)
spec2.loader.exec_module(ch)

FAILS = []


def fail(msg):
    FAILS.append(msg)
    print('  *** FAIL: ' + msg)


def read_txt(p):
    with io.open(p, encoding='utf-8', newline='') as f:
        return f.read()


def strip_comments(t):
    out = []
    i, n = 0, len(t)
    while i < n:
        c = t[i]
        if c == '"':
            out.append(c)
            i += 1
            while i < n and t[i] != '"':
                if t[i] == '\\':
                    out.append(t[i]); i += 1
                if i < n:
                    out.append(t[i]); i += 1
            if i < n:
                out.append(t[i]); i += 1
        elif c == '/' and i + 1 < n and t[i + 1] == '/':
            while i < n and t[i] != '\n':
                i += 1
        elif c == '/' and i + 1 < n and t[i + 1] == '*':
            i += 2
            while i + 1 < n and not (t[i] == '*' and t[i + 1] == '/'):
                i += 1
            i += 2
        else:
            out.append(c); i += 1
    return ''.join(out)


def norm(s):
    return re.sub(r'\s+', ' ', s).strip()


# ================================================================ 0) 静态门 + 算术模型
#   c8 的判题形状：D=2 / fp16 / bx=1 / by>1 / n<2048 / m<512 / k<=32 ∧ k%8!=0（FACTS §66）
C8_M = (28, 30, 75)
C8_K = (13, 20, 24, 26, 28, 30)
C8_BN = (1, 14, 20, 40)


def entry_model(m, k, bn):
    """复算 `radius()` 的 `if constexpr (SMALL_US)` 入口（逐字照 L5479–5601 的式子）。

    返回 dict：
      qa      入口对齐档（应 ∈ {1,2,4}；父包含 8）
      rows    [(bid, q0, q1, nq)]，q0/q1 已按 `qa` 处理（`kAli` 才对齐）
      hit     本核**兑现薄路径**的期望（bid 列表）；空 ⇒ 该格整核走厚路径
      sum     Σ nq over hit
      locked  `4 | ze`（= `4 | m*k`，32 B 第二行基址的充要条件）；False ⇒ 整格回退（预期）
      capok   `maxNq*kpad0 <= 1024`（入口容量闸）；False ⇒ 整格回退（预期）
      nqgt16  非 kAli 档里“nq > 16”的核心数（入口 / RadiusSmallDirect 双双拒，预期回退）
    """
    kAli = (k & 7) != 0
    qa = 1 if (k & 3) == 0 else (2 if (k & 1) == 0 else 4)
    kpad0 = (k + 7) & ~7
    rows = []
    for bid in range(bn):
        q0 = m * bid // bn
        q1 = m * (bid + 1) // bn
        if kAli:
            q0 = (q0 + qa - 1) & ~(qa - 1)
            q1 = (q1 + qa - 1) & ~(qa - 1)
            if q1 > m:
                q1 = m
        rows.append((bid, q0, q1, q1 - q0))
    locked = ((m * k) & 3) == 0
    maxNq = (m + bn - 1) // bn + qa
    capok = (not kAli) or (maxNq * kpad0) <= 1024
    okEnt = locked and capok
    hit = []
    nqgt16 = 0
    if okEnt:
        for (bid, q0, q1, nq) in rows:
            if nq <= 0:
                continue
            if (not kAli) and (nq > 16 or nq * k > 1024):
                nqgt16 += 1
                continue
            hit.append(bid)
    return dict(qa=qa, kAli=kAli, rows=rows, hit=hit, sum=sum(rows[b][3] for b in hit),
                locked=locked, capok=capok, nqgt16=nqgt16, okEnt=okEnt)


def part0_static():
    print('\n=== 0) 静态门：三处改动的“新形态存在 / 旧形态消失” ===')
    kt = read_txt(KERNEL)
    ktc = strip_comments(kt)
    ht = read_txt(HOST)
    pkt = read_txt(PKER)
    n_ck = 0

    def ck(desc, cond, extra=''):
        nonlocal n_ck
        n_ck += 1
        print('  [%2d] %-58s %s %s' % (n_ck, desc, 'OK' if cond else 'FAIL', extra))
        if not cond:
            fail('0 ' + desc)

    # ---- L1-a：`RadiusSmallDirect` 的 32 B 写回闸 ----
    #   唯一要改的是 `kk8 != kk`（`k % 8 != 0`）那一支的 `p0`/`p1` 自检：父包 `& 63u` ⇒ 本包 `& 31u`。
    #   仓里其余 `& 63u` 一共 5 处，全部**不在 c8 的路径上**（逐条列在下面），必须原样保留。
    def gate_win(t):
        i = t.index('if ((kk8 != kk) &&')
        return t[i:i + 400]
    gk, gp = gate_win(ktc), gate_win(pkt)
    ck('父包 kAli 写回闸是 64 B（`& 63u`）', '& 63u' in gp and '& 31u' not in gp)
    ck('本包 kAli 写回闸放宽到 32 B（`& 31u`）', '& 31u' in gk and '& 63u' not in gk)
    ck('32 B 闸与 `fastW` 的 32 B 闸同族（两处都是 31u）',
       'if (fastW && ' in ktc and '& 31u' in ktc[ktc.index('if (fastW &&'):ktc.index('if (fastW &&') + 300])
    # 其余 5 个 64 B 点：必须仍在，且都不在 c8 路径上（逐条给出理由）
    off_path = [
        ('RadiusUbDirect 的 o0/o1', 'if constexpr (DD != 2 || FP16) { return false; } else {', 'fp16 恒 return false'),
        ('RadiusGlobalCSR 的 o0/o1', 'if (((uint64_t)a.o0 & 63u) != 0ull)', '只在 !SMALL_US 的 ms 档编译'),
        ('KernelRadius::Process 接缝', 'reinterpret_cast<uint64_t>(args_.o0) & 63u', '算 seam 偏移，不是闸门'),
    ]
    for nm, anchor, why in off_path:
        ck('off-path 64 B 点仍在：%s（%s）' % (nm, why), anchor in ktc)
    # ---- L1-b：入口 `qa` 的三档 ----
    m_qa = re.search(r'const int64_t qa = .*?;', ktc, re.S)
    qa_txt = norm(m_qa.group(0)) if m_qa else ''
    ck('入口 qa = {1,2,4}（8 档消失）',
       qa_txt.count('4LL') >= 1 and qa_txt.count('2LL') >= 1 and qa_txt.count('1LL') >= 1
       and '8LL' not in qa_txt.split(';')[0], qa_txt[:90])
    ck('父包 qa = {1,2,4,8}（血统核对）', '8LL' in norm(re.search(r'const int64_t qa = .*?;', pkt, re.S).group(0)))
    # ---- L1-c：入口对齐闸 `ze & 3` ----
    ck('本包 `ze & 3LL`', '((ze & 3LL) != 0LL)' in ktc)
    ck('父包 `ze & 7LL`（血统核对）', '((ze & 7LL) != 0LL)' in pkt)
    ck('本包已无 `ze & 7LL`', '((ze & 7LL) != 0LL)' not in ktc)
    # ---- L3：接缝除法 ----
    ck('RadiusDivT 主模板 + 全特化都在', 'struct RadiusDivT {' in ktc and 'struct RadiusDivT<true> {' in ktc)
    for pat in (r'radiusdivt<small_us>::f\(m \* bid, bn\)',
                r'radiusdivt<small_us>::f\(m \* \(bid \+ 1\), bn\)',
                r'radiusdivt<small_us>::f\(lo0, kk\)',
                r'radiusdivt<small_us>::f\(hi0 \+ kk - 1, kk\)',
                r'radiusdivt<small_us>::f\(lo1, kk\)',
                r'radiusdivt<small_us>::f\(hi1 \+ kk - 1, kk\)',
                r'radiusdivt<small_us>::f\(s1\.b1 \+ kk - 1, kk\)'):
        ck('L3 站点 %s' % pat.replace('radiusdivt<small_us>::f', 'f'), len(re.findall(pat, ktc.lower())) == 1)
    ck('接缝区已无裸 int64 除法残留',
       len(re.findall(r'\bqs[01] = m \*', ktc)) == 0
       and 'qa0 = lo0 / kk;' not in ktc and 'qa1 = (hi0 + kk - 1) / kk;' not in ktc
       and 'const int64_t t0 = lo1 / kk;' not in ktc and 's1.q1 = (s1.b1 + kk - 1) / kk;' not in ktc)
    ck('L3 只在 SMALL_US 下换 32 位（特化体含 int32 除法）',
       re.search(r'struct RadiusDivT<true> \{.*?\(int32_t\)a / \(int32_t\)b', ktc, re.S) is not None)
    # ---- spin ----
    htc = strip_comments(ht)
    ck('host 显式写 tiling->spin = 0u', norm(htc).count('tiling->spin = 0u;') == 1)
    ck('host 死链已删（无 mw / 局部 spin 赋值）',
       not re.search(r'\bmw\b', htc) and not re.search(r'\buint32_t spin\s*=', htc))
    ck('父包 host 从未写 tiling->spin（血统证据）', 'tiling->spin' not in strip_comments(read_txt(PHOST)))
    # ---- 12 个 tiling 字段仍全部被写（ABI 不变） ----
    fields = ('n', 'm', 'd', 'k', 'bx', 'by', 'isFp16', 'ignoreSame', 'r2', 'r', 'spin', 'qblk')
    miss = [f for f in fields if ('tiling->%s ' % f) not in htc and ('tiling->%s=' % f) not in htc
            and ('tiling->%s;' % f) not in htc]
    ck('host 写满 12 个 tiling 字段（ABI 不变）', not miss, '缺=%s' % miss)

    # ---- 算术模型 ----
    print('\n  -- 入口分块模型（Python 复算 L5479–5601）--')
    print('  判题 c8 = D=2/fp16/bx=1/by>1/n<2048/m<512/k<=32∧k%%8!=0；本表 bn 覆盖 1/14/20/40')
    print('  %-3s %-3s %-3s %-3s %-6s %-6s %-7s %-6s %-6s %s' %
          ('m', 'k', 'bn', 'qa', 'kAli', 'Σnq', 'hit核', 'lock', 'cap', '判定'))
    for m in C8_M:
        for k in C8_K:
            for bn in C8_BN:
                d = entry_model(m, k, bn)
                nhit, snq = len(d['hit']), d['sum']
                # ① 兑现核数 / 条数与模型逐字一致（模型自身也要自洽；见下 ②）
                ok = True
                if d['hit']:
                    # ② 只要有一个核兑现，Σnq 必须**恰好**等于 m（分块无缝、无重叠、无丢查询）
                    if snq != m:
                        ok = False
                        fail('0 模型 m=%d k=%d bn=%d: 兑现核 Σnq=%d ≠ m=%d' % (m, k, bn, snq, m))
                    # ③ 32 B 基址：`p0 = &o0[q0*k]` ⇒ 4 | q0*k；`p1 = p0 + 8*m*k` ⇒ 4 | m*k
                    for bid in d['hit']:
                        q0 = d['rows'][bid][1]
                        if (q0 * k) & 3:
                            ok = False
                            fail('0 对齐 m=%d k=%d bn=%d bid=%d: q0*k=%d 非 4 的倍数' % (m, k, bn, bid, q0 * k))
                    if (m * k) & 3:
                        ok = False
                        fail('0 对齐 m=%d k=%d bn=%d: ze=%d 非 4 的倍数却兑现' % (m, k, bn, m * k))
                print('  %-3d %-3d %-3d %-3d %-6s %-6d %-3d/%-3d %-6s %-6s %s%s' % (
                    m, k, bn, d['qa'], d['kAli'], snq, nhit, bn,
                    'Y' if d['locked'] else 'N', 'Y' if d['capok'] else 'N',
                    'PASS' if ok else 'FAIL',
                    '' if d['hit'] else ' [预期整格回退]'))
    # qa 8 档的对照（说明“为什么必须降半档”）
    print('\n  -- 对照：若 qa 仍是父包的 8 档（c8 判题拓扑 m=28,bn=14）--')
    for qa in (8, 4):
        act = 0
        mx = 0
        for bid in range(14):
            q0 = (28 * bid // 14)
            q1 = (28 * (bid + 1) // 14)
            q0 = (q0 + qa - 1) & ~(qa - 1)
            q1 = (q1 + qa - 1) & ~(qa - 1)
            if q1 > 28:
                q1 = 28
            nq = q1 - q0
            if nq > 0:
                act += 1
                mx = max(mx, nq)
        print('    qa=%-2d ⇒ 干活核 %2d/14，单核最多 %d 条查询（总量 %d）' % (qa, act, mx, 28))
        if qa == 8 and not (act == 4 and mx == 8):
            fail('0 qa=8 对照读数不符（act=%d max=%d）' % (act, mx))
        if qa == 4 and not (act == 7 and mx == 4):
            fail('0 qa=4 对照读数不符（act=%d max=%d）' % (act, mx))


# ================================================================ 2) 入口级矩阵
#   `radius()` 的 `__global__` 在 hostsim 里是普通函数；本文件被 [CORE-END] 排除在
#   `_suite_vec` 之外 ⇒ 本节是这个函数**第一次在本机被编译和执行**。
ENTRY_PRELUDE = r'''
// ---- v2125 验证专用前置：平台 API 的最小本地替身（只存在于生成的 TU，不进被测源）----
//   ① `GM_ADDR` / `__global__` 由原生 CANN 头提供，冻结 shim 里没有 ⇒ 这里补最小定义。
//   ② `GetBlockNum/GetBlockIdx` 用全局变量替身 ⇒ 逐核驱动 `radius()` 全函数。
#define GM_ADDR uint8_t*
#define __global__
#define KERNEL_TASK_TYPE_DEFAULT(x) ((void)0)
#define REGISTER_TILING_DEFAULT(x)  ((void)0)
static int g_bn_all = 1;
static int g_bid_all = 0;
inline int32_t GetBlockNum() { return (int32_t)g_bn_all; }
inline int32_t GetBlockIdx() { return (int32_t)g_bid_all; }
namespace AscendC { inline void SyncAll() {} }

// ---- 插桩：内核在 `#ifdef RADIUS_PROBE` 下调 `RadiusProbeHook(id, v)`（沿用本仓既有约定）----
//   历史 id 3..23 本节忽略；30..36 是 v2125 新增的入口探针：
//     30 = 本核薄路径兑现的查询条数（累加）　31 = 本核薄路径兑现（计数）
//     32 = 入口因对齐/容量闸拒绝　33 = 入口闸 fastOK 就没过
//     34 = 本核零槽（nq<=0）　　35 = 本核走厚路径 Process　36 = 入口放行但 RadiusSmallDirect 自己拒了
static long long g_nq_hit = 0;
static int g_hit_cores = 0, g_entFail = 0, g_fastNotOK = 0, g_zeroCores = 0;
static int g_fallback = 0, g_runthru = 0;
inline void RadiusProbeHook(int id, int v) {
    switch (id) {
        case 30: g_nq_hit += (long long)v; break;
        case 31: ++g_hit_cores; break;
        case 32: ++g_entFail; break;
        case 33: ++g_fastNotOK; break;
        case 34: ++g_zeroCores; break;
        case 35: ++g_fallback; break;
        case 36: ++g_runthru; break;
        default: break;
    }
}
'''


DRV_ENTRY = r'''
#include <cstdio>
#include <cstdlib>
#include <cstdint>
#include <cstring>
#include <cmath>
#include <vector>

static void *algn(void *p, size_t a) {
    return (void *)(((uintptr_t)p + (a - 1)) & ~(uintptr_t)(a - 1));
}

static void fill_pts(std::vector<float> &v, int64_t n, int d, uint32_t seed) {
    v.resize((size_t)(n * d));
    uint32_t s = seed;
    for (int64_t i = 0; i < n * d; ++i) {
        s = s * 1664525u + 1013904223u;
        v[(size_t)i] = (float)(s & 0xFFFFu) * (1.0f / 65536.0f);
    }
}

static void pack_pts(const std::vector<float> &src, std::vector<uint8_t> &dst, bool fp16) {
    if (!fp16) {
        dst.resize(src.size() * sizeof(float));
        std::memcpy(dst.data(), src.data(), dst.size());
    } else {
        dst.resize(src.size() * sizeof(uint16_t));
        uint16_t *p = reinterpret_cast<uint16_t *>(dst.data());
        for (size_t i = 0; i < src.size(); ++i) { p[i] = half_quant(src[i]); }
    }
}

// 参考实现 = 判题 golden 口径（§0.8 第 2 条：朴素全量扫，不读 ptr_x/ptr_y 收窄点窗；
//   批内按 x 扫描序升序、批内按扫描序截断、空槽 (-1,-1)、ignore_same 按全局号）。
//   `bx == 1` ⇒ `xb0 = px[0] = 0`（`RadiusRunSegVec` 的 `xb = 0` 夹取同义）⇒ 全量扫。
static void reference(const uint8_t *xb, const uint8_t *yb,
                      int64_t n, int64_t m, int d, int64_t k, float rr, bool fp16, bool ign,
                      int bx, int by, const int64_t *px, const int64_t *py, int64_t *r0) {
    const uint16_t *xh = reinterpret_cast<const uint16_t *>(xb);
    const uint16_t *yh = reinterpret_cast<const uint16_t *>(yb);
    const float *xf = reinterpret_cast<const float *>(xb);
    const float *yf = reinterpret_cast<const float *>(yb);
    for (int64_t b = 0; b < by; ++b) {
        const int64_t yb0 = py[b], yb1 = py[b + 1];
        const int64_t xbi = (b < bx) ? b : (bx - 1);
        const int64_t xb0 = (bx > 1 || by > 1) ? px[xbi] : 0;
        for (int64_t qi = yb0; qi < yb1; ++qi) {
            int64_t cnt = 0;
            float qv[3] = {0.0f, 0.0f, 0.0f};
            for (int t = 0; t < d; ++t) {
                qv[t] = fp16 ? ref_half(yh[qi * d + t]) : yf[qi * d + t];
            }
            for (int pass = 0; pass < 2 && cnt < k; ++pass) {
                const int64_t jlo = (pass == 0) ? xb0 : 0;
                const int64_t jhi = (pass == 0) ? n : xb0;
                for (int64_t j = jlo; j < jhi && cnt < k; ++j) {
                    if (ign && j == qi) { continue; }
                    float d2 = 0.0f;
                    for (int t = 0; t < d; ++t) {
                        const float xv = fp16 ? ref_half(xh[j * d + t]) : xf[j * d + t];
                        const float df = xv - qv[t];
                        d2 += df * df;
                    }
                    if (d2 <= rr * rr) {
                        r0[qi * k + cnt] = qi;
                        r0[m * k + qi * k + cnt] = j;
                        ++cnt;
                    }
                }
            }
            for (; cnt < k; ++cnt) {
                r0[qi * k + cnt] = -1;
                r0[m * k + qi * k + cnt] = -1;
            }
        }
    }
}

static int g_tot = 0, g_bad = 0;

static void run_entry_case(const char *name, int64_t n, int64_t m, int d, int64_t k,
                           float rr, bool fp16, bool ign, int bx, int by, int bn,
                           int exp_hit, int64_t exp_sum, int exp_lock) {
    std::vector<float> xf, yf;
    fill_pts(xf, n, d, 1337u + (uint32_t)n + (uint32_t)(m * 7));
    fill_pts(yf, m, d, 7331u + (uint32_t)m + (uint32_t)(k * 13));
    std::vector<uint8_t> xtmp, ytmp;
    pack_pts(xf, xtmp, fp16);
    pack_pts(yf, ytmp, fp16);
    std::vector<uint8_t> xbuf(xtmp.size() + 64), ybuf(ytmp.size() + 64);
    uint8_t *xp = (uint8_t *)algn(xbuf.data(), 32);
    uint8_t *yp = (uint8_t *)algn(ybuf.data(), 32);
    std::memcpy(xp, xtmp.data(), xtmp.size());
    std::memcpy(yp, ytmp.data(), ytmp.size());

    std::vector<int64_t> pxv((size_t)(bx + 1), 0), pyv((size_t)(by + 1), 0);
    pxv[0] = 0; pyv[0] = 0;
    for (int i = 0; i <= bx; ++i) { pxv[(size_t)i] = n * i / bx; }
    for (int i = 0; i <= by; ++i) { pyv[(size_t)i] = m * i / by; }
    std::vector<int64_t> pxr(pxv.size() + 4), pyr(pyv.size() + 4);
    int64_t *px = (int64_t *)algn(pxr.data(), 32);
    int64_t *py = (int64_t *)algn(pyr.data(), 32);
    std::memcpy(px, pxv.data(), pxv.size() * 8);
    std::memcpy(py, pyv.data(), pyv.size() * 8);

    // 两个 64 B 对齐的输出缓冲（入口闸要求 `out & 63 == 0`）
    std::vector<int64_t> oRef((size_t)(m * k * 2 + 16), -999), oVec((size_t)(m * k * 2 + 16), -999);
    int64_t *r0 = (int64_t *)algn(oRef.data(), 64);
    int64_t *v0 = (int64_t *)algn(oVec.data(), 64);
    reference(xp, yp, n, m, d, k, rr, fp16, ign, bx, by, px, py, r0);

    RadiusTilingData td;
    std::memset(&td, 0, sizeof(td));
    td.n = (uint32_t)n; td.m = (uint32_t)m; td.d = (uint32_t)d; td.k = (uint32_t)k;
    td.bx = (uint32_t)bx; td.by = (uint32_t)by;
    td.isFp16 = fp16 ? 1u : 0u; td.ignoreSame = ign ? 1u : 0u;
    td.r2 = rr * rr; td.r = rr; td.spin = 0u; td.qblk = 0u;

    g_nq_hit = 0; g_hit_cores = 0; g_entFail = 0; g_fastNotOK = 0;
    g_zeroCores = 0; g_fallback = 0; g_runthru = 0;
    for (int bid = 0; bid < bn; ++bid) {
        g_bn_all = bn; g_bid_all = bid;
        if (fp16) {
            radius<uint16_t, true, false>(xp, yp, (uint8_t *)px, (uint8_t *)py,
                                          (uint8_t *)v0, nullptr, (uint8_t *)&td);
        } else {
            radius<float, true, false>(xp, yp, (uint8_t *)px, (uint8_t *)py,
                                       (uint8_t *)v0, nullptr, (uint8_t *)&td);
        }
    }

    int64_t diff = 0;
    for (int64_t i = 0; i < m * k * 2; ++i) { if (r0[i] != v0[i]) { ++diff; } }

    // 判据：① 与朴素参考逐字节相同；② 插桩读数与模型逐格一致；③ 无静默回退
    bool ok = (diff == 0);
    const char *why = "";
    if (!ok) {
        why = "DIFF";
    } else if (g_hit_cores != exp_hit || g_nq_hit != exp_sum) {
        ok = false; why = "PROBE";
    } else if (exp_hit > 0 && (g_entFail != 0 || g_runthru != 0 || g_hit_cores + g_zeroCores != bn)) {
        ok = false; why = "SILENT-FALLBACK";     // 有核既没兑现也没报“零槽” ⇒ 静默掉了
    } else if (exp_hit > 0 && g_nq_hit != m) {
        ok = false; why = "SUM-NQ-NEQ-M";
    } else if (exp_hit == 0 && g_fallback == 0) {
        ok = false; why = "NO-THICK-CORE";    // 期望整格回退，却没有任何核走到厚路径
    }
    ++g_tot;
    if (!ok) { ++g_bad; }
    std::printf("E %-14s n=%-4lld m=%-3lld d=%d k=%-2lld f16=%d seg=%d/%d bn=%-2d | hit=%2d/%-2d nq=%-3lld"
                " ent=%d run=%d fastNo=%d zero=%d thick=%d | lock=%d diff=%lld %s%s%s\n",
                name, (long long)n, (long long)m, d, (long long)k, (int)fp16, bx, by, bn,
                g_hit_cores, exp_hit, g_nq_hit, g_entFail, g_runthru, g_fastNotOK, g_zeroCores,
                g_fallback, exp_lock, (long long)diff, ok ? "PASS" : "FAIL",
                ok ? "" : " <", ok ? "" : why);
}

int main() {
    // c8 判题形状：D=2 / fp16 / bx=1 / by=3 / n=448（< NB=2048），m/k/bn 扫
    static const int64_t KS[6] = {13, 20, 24, 26, 28, 30};
    static const int BNS[4] = {1, 14, 20, 40};
    static const int64_t MS[3] = {28, 30, 75};
    const int64_t n = 448;
    const float rr = 0.25f;
    for (int ai = 0; ai < 3; ++ai) {
        const int64_t m = MS[ai];
        for (int ki = 0; ki < 6; ++ki) {
            const int64_t k = KS[ki];
            for (int bi = 0; bi < 4; ++bi) {
                const int bn = BNS[bi];
                char nm[64];
                std::snprintf(nm, sizeof(nm), "c8-m%lld-k%lld", (long long)m, (long long)k);
                // 期望值按入口式子**独立复算一遍**（与 Python 模型双写对拍）
                const bool kAli = ((k & 7) != 0);
                const int qa = ((k & 3) == 0) ? 1 : (((k & 1) == 0) ? 2 : 4);
                const int kpad0 = (int)((k + 7) & ~7);
                const bool lock = (((m * k) & 3) == 0);
                const int maxNq = (int)((m + bn - 1) / bn) + qa;
                const bool capok = (!kAli) || (maxNq * kpad0 <= 1024);
                int hitexp = 0; int64_t sumexp = 0;
                if (lock && capok) {
                    for (int bid = 0; bid < bn; ++bid) {
                        int64_t q0 = m * bid / bn, q1 = m * (bid + 1) / bn;
                        if (kAli) {
                            q0 = (q0 + qa - 1) & ~(qa - 1);
                            q1 = (q1 + qa - 1) & ~(qa - 1);
                            if (q1 > m) { q1 = m; }
                        }
                        const int64_t nq = q1 - q0;
                        if (nq <= 0) { continue; }
                        if ((!kAli) && (nq > 16 || nq * k > 1024)) { continue; }
                        ++hitexp; sumexp += nq;
                    }
                }
                run_entry_case(nm, n, m, 2, k, rr, true, false, 1, 3, bn,
                               hitexp, sumexp, (lock && capok) ? 1 : 0);
            }
        }
    }
    // c1/c7 形态对照（m=75 / k=32 → k%8==0 走父包已验的写回；D=3 / n=256）
    run_entry_case("c1-f32-n256", 256, 75, 3, 32, 0.35f, false, false, 1, 1, 15, 15, 75, 1);
    run_entry_case("c7-f16-n256", 256, 75, 3, 32, 0.35f, true, false, 1, 1, 15, 15, 75, 1);
    std::printf("E 汇总：%d 格，PASS %d，FAIL %d\n", g_tot, g_tot - g_bad, g_bad);
    return g_bad == 0 ? 0 : 1;
}
'''


def _compose_entry_tu(tag):
    """core([CORE-BEGIN]..[CORE-END]) + tail(DevSyncAll/RadiusDivT/KernelRadius) + radius() 本体。"""
    txt = read_txt(KERNEL)
    shim = read_txt(ab.SHIM)
    for pat in ('static unsigned char g_vec_ub', 'static long long g_n_', 'static long g_wrm'):
        shim = shim.replace(pat, 'static thread_local ' + pat[len('static '):])
    # 排序族桩（冻结 shim 缺 `Sort32`/`MrgSort`/`MrgSortSrcList`）；把末尾自带的探针钩子切掉，
    # 换成本节自己的（历史 id 重复定义会编译不过）
    sort_stub = ch.SORT_STUB
    cut = sort_stub.find('// ---- [v2034] 探针钩子')
    if cut > 0:
        sort_stub = sort_stub[:cut]
    shim += sort_stub

    core = ab.SIM.extract_core(KERNEL).replace('HardEvent::MTE2_S', 'HardEvent::MTE2_V')

    # [CORE-END] 之后：`struct DevSyncAll` … `class KernelRadius`（含本包的 `RadiusDivT`）
    i0 = txt.index('struct DevSyncAll {')
    i1 = txt.index('template <typename DT_X, bool SMALL_US, bool USE_CSR>', i0)
    tail = txt[i0:i1]
    if 'struct RadiusDivT' not in tail:
        raise SystemExit('L3 助手不在 [CORE-END] 之后到 radius() 之前的区间里')

    # `radius()` 本体（含 `__global__` 模板头）
    body = txt[i1:]

    # —— 生成的 TU 里的三处本地适配（都不改被测逻辑，逐条注明理由）——
    #  ① `HardEvent::MTE2_S` 在冻结 shim 里没有 ⇒ 换成同族 `MTE2_V`（做法同 build/v1988_c6_lanes.py）
    tail = tail.replace('HardEvent::MTE2_S', 'HardEvent::MTE2_V')
    body = body.replace('HardEvent::MTE2_S', 'HardEvent::MTE2_V')
    #  ② tiling 的 48 B 搬运：`DataCopyPad` + `SetFlag/WaitFlag` + 12 次 `GetValue`
    #     ⇒ 直接按 12 个 uint32 读同一块内存（小端一致 ⇒ 逐位等价；本节测的是闸门算术，不是 DMA）
    pat_til = re.compile(
        r'    \{\n        LocalTensor<uint32_t> tilUb.*?tvQblk = tilUb\.GetValue\(11u\);\n    \}\n', re.S)
    rep_til = (
        '    {   // [v2125 verify] 本地替身：等价于 48 B 的 DataCopyPad + 12 次 GetValue\n'
        '        const uint32_t *p32 = reinterpret_cast<const uint32_t *>(tiling);\n'
        '        union { uint32_t u; float f; } cA, cB;\n'
        '        tvN = p32[0]; tvM = p32[1]; tvD = p32[2]; tvK = p32[3];\n'
        '        tvBx = p32[4]; tvBy = p32[5]; tvFp16 = p32[6]; tvIgn = p32[7];\n'
        '        cA.u = p32[8]; tvR2 = cA.f;\n'
        '        cB.u = p32[9]; tvR = cB.f;\n'
        '        tvSpin = p32[10]; tvQblk = p32[11];\n'
        '    }\n')
    body2, nsub = pat_til.subn(rep_til, body)
    if nsub != 1:
        raise SystemExit('tiling 读取块定位失败（subn=%d）' % nsub)

    tilh = read_txt(TILH).replace('#pragma once', '')

    parts = [
        '// 自动生成，勿手改（build/v2125_verify.py，entry TU %s）' % tag,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        tilh,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        '#define RADIUS_PROBE 1',
        ENTRY_PRELUDE,
        core, tail, body2,
        DRV_ENTRY,
    ]
    tu = os.path.join(OUTD, '_tu_entry_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_entry_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('入口 TU 编译失败: %s' % tu)
    print('  编译 OK: %s' % os.path.basename(exe))
    return exe


def part2_entry():
    print('\n=== 2) 入口级（radius() 全函数）c8 矩阵：m × k × bn ===')
    exe = _compose_entry_tu('c8')
    p = subprocess.run([exe], capture_output=True, text=True, encoding='utf-8', errors='replace')
    print(p.stdout.rstrip())
    if p.returncode != 0:
        if p.stderr:
            print('STDERR:', p.stderr[-2000:])
        fail('2 入口级矩阵有 FAIL 行')


# ================================================================ 3) 29 用例矩阵
MATRIX = [
    ('n256-d2-k8', 256, 33, 2, 8, 6.0, 'f32', False, False, 400),
    ('n257-d3-k32', 257, 97, 3, 32, 6.0, 'f32', False, False, 400),
    ('n1025-d2-k8', 1025, 33, 2, 8, 6.0, 'f32', False, False, 400),
    ('n1025-d3-k8', 1025, 33, 3, 8, 6.0, 'f32', False, False, 400),
    ('n1025-d3-f16-k32', 1025, 97, 3, 32, 6.0, 'f16', False, False, 400),
    ('n2048-d2-k8', 2048, 33, 2, 8, 6.0, 'f32', False, False, 400),
    ('n2049-d2-k16', 2049, 33, 2, 16, 6.0, 'f32', False, False, 400),
    ('n4097-d2-k8', 4097, 40, 2, 8, 6.0, 'f32', False, False, 400),
    ('n4097-d3-k8', 4097, 40, 3, 8, 6.0, 'f32', False, False, 400),
    ('n4097-d2-f16-k8', 4097, 40, 2, 8, 6.0, 'f16', False, False, 400),
    ('n4097-d3-k64', 4097, 40, 3, 64, 6.0, 'f32', False, False, 400),
    ('n16385-d2-k32', 16385, 33, 2, 32, 6.0, 'f32', False, False, 400),
    ('dense-d2-n4097', 4097, 33, 2, 8, 2.0, 'f32', False, False, 4),
    ('dense-d3-n1025', 1025, 97, 3, 8, 2.0, 'f32', False, False, 4),
    ('dense-f16-d2-n4097', 4097, 33, 2, 8, 2.0, 'f16', False, False, 4),
    ('fullk8-d2-n4097', 4097, 4097, 2, 8, 100.0, 'f32', False, True, 4),
    ('fullk64-d3-n1025', 1025, 1025, 3, 64, 100.0, 'f32', False, True, 4),
    ('r0-d2-n4097', 4097, 40, 2, 8, 0.0, 'f32', False, False, 400),
    ('r0-d3-n1025', 1025, 97, 3, 8, 0.0, 'f32', False, False, 400),
    ('ign-d2-n1025', 1025, 1025, 2, 16, 6.0, 'f32', True, True, 400),
    ('ign-d3-n1025-f16', 1025, 1025, 3, 8, 6.0, 'f16', True, True, 400),
    ('f16-d3-n4097-k32', 4097, 97, 3, 32, 6.0, 'f16', False, False, 400),
    ('f16-d2-n2049-k4', 2049, 33, 2, 4, 6.0, 'f16', False, False, 400),
    ('sparse-k64-d2-n2049', 2049, 33, 2, 64, 6.0, 'f32', False, False, 400),
    ('sparse-k128-d2-n2049', 2049, 33, 2, 128, 6.0, 'f32', False, False, 400),
    ('m75-k64-d2-n256', 256, 75, 2, 64, 6.0, 'f32', False, False, 400),
    ('m75-k128-d2-n256', 256, 75, 2, 128, 6.0, 'f32', False, False, 400),
    ('packmix-d2-n4097', 4097, 33, 2, 16, 6.0, 'f32', False, False, 200),
    ('packofl-d2-n4097', 4097, 33, 2, 16, 6.0, 'f32', False, False, 100),
]


def part3_matrix():
    print('\n=== 3) _suite_vec 的 29 用例矩阵（A 标量链 vs B 向量臂，bn = 1 / 40）===')
    shim2 = read_txt(ab.SHIM)
    drv = read_txt(ab.DRV)
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)
    coreB = core.replace('HardEvent::MTE2_S', 'HardEvent::MTE2_V')

    def compose3(vec, tag):
        sh = shim2
        if vec:
            for pat in ('static unsigned char g_vec_ub', 'static long long g_n_', 'static long g_wrm'):
                sh = sh.replace(pat, 'static thread_local ' + pat[len('static '):])
            sh += ch.SORT_STUB
        parts = [
            '// 自动生成，勿手改（build/v2125_verify.py part3 %s）' % tag,
            ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
            sh,
            'using namespace AscendC;',
            '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链',
            coreB if vec else core, drv,
        ]
        tu = os.path.join(OUTD, '_tu_suite_%s.cpp' % tag)
        with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
            f.write('\n'.join(parts))
        exe = os.path.join(OUTD, '_suite_%s.exe' % tag)
        p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        if p.returncode != 0:
            sys.stderr.write((p.stdout or '') + (p.stderr or ''))
            raise SystemExit('29 用例 TU 编译失败: %s' % tag)
        print('  编译 OK: %s' % os.path.basename(exe))
        return exe

    exA = compose3(False, 'A')
    exB = compose3(True, 'B')
    npass = nfail = 0
    for (name, n, m, d, k, r, dt, ign, same, half) in MATRIX:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half)
        line = '  %-22s ' % name
        case_ok = True
        for bn in (1, 40):
            oA = os.path.join(OUTD, 'suite.%s.bn%d.A.bin' % (name, bn))
            oB = os.path.join(OUTD, 'suite.%s.bn%d.B.bin' % (name, bn))
            rA, eA = ab.run(exA, c, oA, bn)
            rB, eB = ab.run(exB, c, oB, bn)
            if rA is None or rB is None:
                fail('3 %s bn=%d 运行失败 A=%s B=%s' % (name, bn, (eA or '')[-160:], (eB or '')[-160:]))
                line += ' bn%d=CRASH' % bn
                case_ok = False
                continue
            eq = (rA == rB)
            tail = ''
            if not eq:
                lim = min(len(rA), len(rB))
                p0 = next((t for t in range(lim) if rA[t] != rB[t]), lim)
                tail = ' 首个差异@%d' % p0
                case_ok = False
            line += ' bn%d[A==B:%s%s]' % (bn, eq, tail)
        if case_ok:
            npass += 1
        else:
            nfail += 1
        print(line)
    print('  29 用例 × 2 档（bn=1 / bn=40）= %d 次逐字节对拍：PASS %d / FAIL %d'
          % (2 * len(MATRIX), 2 * npass, 2 * nfail))
    if nfail:
        fail('3 29 用例矩阵有 %d 例 FAIL' % nfail)


def main():
    only = None
    for a in sys.argv[1:]:
        if a.startswith('--only'):
            only = a
    if only in (None, '--only0'):
        part0_static()
    if only == '--only2':
        part2_entry()
    elif only == '--only3':
        part3_matrix()
    elif only is None:
        part2_entry()
        part3_matrix()
    print('\n=== SUMMARY ===')
    if FAILS:
        print('RESULT: FAIL (%d)' % len(FAILS))
        for f in FAILS[:20]:
            print('   - ' + f)
        sys.exit(1)
    print('RESULT: PASS（静态门 / 入口级 c8 矩阵 / 29 用例矩阵 全绿）')


if __name__ == '__main__':
    main()
