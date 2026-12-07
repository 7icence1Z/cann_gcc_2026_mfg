# -*- coding: utf-8 -*-
"""生成 `ops/radius/v2046-c6-brcb`（唯一变量 = `RadiusUbDirect` 的批量预扫换 Gather 广播）。

血统：`ops/radius/v2045-csr-v4`（md5 4D74132E01DDE19E9698D1A16718E88D）。
本脚本只做**区间替换**（按行锚点定位，不依赖行尾空白），四个文件里只有
`op_kernel/radius.cpp` 会不同；另外三个文件逐字节拷贝。

用法：python -B build/v2046_c6/make_v2046.py
退出码 0 = 生成成功且自检全过（LF-only / 未超 390 KB / 每个锚点唯一命中）。
"""
import hashlib
import io
import os
import re
import shutil
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
PARENT = os.path.join(ROOT, 'ops', 'radius', 'v2045-csr-v4')
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2046-c6-brcb')
PARENT_MD5 = '4D74132E01DDE19E9698D1A16718E88D'
KEEP = ['op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']


def md5(path):
    with io.open(path, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest().upper()


def find(lines, needle, start=0, exact=True):
    """返回唯一命中行号；0 或 >1 命中都直接失败（锚点必须唯一）。"""
    hit = []
    for i in range(start, len(lines)):
        s = lines[i].strip()
        if (s == needle) if exact else s.startswith(needle):
            hit.append(i)
    if len(hit) != 1:
        raise SystemExit('锚点命中 %d 次（要求 1）: %r' % (len(hit), needle))
    return hit[0]


def find_close(lines, start, indent):
    """从 start 起找第一条**恰好** indent 个空格 + '}' 的行（用于块尾）。"""
    pat = re.compile(r'^ {%d}\}$' % indent)
    for i in range(start, len(lines)):
        if pat.match(lines[i]):
            return i
    raise SystemExit('找不到缩进 %d 的块尾（起点 %d）' % (indent, start))


# ---------------------------------------------------------------- 新文本
NEW_LAYOUT = '''    // ---- UB 布局（最坏情形 n=8192 / kk=32，uEnd = 183680 B < 188 KB = 192512 B）----
    //   [v2046] 相对 v2045 的切法只动一处：`uIXI` 32896 B → 8192 B（恒等表收到 2048 槽），
    //   腾出的 24704 B 给 x0/x1 的 8 段广播面（各 16384 B）与 rowI 静态斜坡（2048 B）；
    //   `ymap` 复用载入后死亡的 `uIXC`，`d2b`/`ttb` 仍复用载入后死亡的 `uRAW`。
    const int32_t uMK   = 0;        // 1024   命中掩码（alN 位；批量档只写前 512 B = 4096 bit）
    const int32_t uIXI  = 1024;     // 8192   恒等表（2048 int32；残差路 S ≤ 2048 够用，慢路 u0≥4 事后补偏移）
    const int32_t uC0   = 9216;     // 32768  x0
    const int32_t uC1   = 41984;    // 32768  x1
    const int32_t uRAW  = 74752;    // 32768  载入期 = raw 分块（4096 点）；**载入后 = d2b[4096]+ttb[4096]**
    const int32_t uIXC  = 107520;   // 16384  载入期 = 分块字节偏移表 ixc；**载入后 = ymap[4096]（v2046 复用）**
    const int32_t uT1   = 123904;   // 8192   tmp1（j 行压实）
    const int32_t uX0R  = 132096;   // 16384  [v2046] x0 的 8 段广播面（8 × 512 float，段内都是 c0[0..511]）
    const int32_t uX1R  = 148480;   // 16384  [v2046] x1 的 8 段广播面
    const int32_t uD2   = 164864;   // 2048   d2（512 lane）
    const int32_t uTT   = 166912;   // 2048   tt（512 lane）
    const int32_t uROWA = 168960;   // 2048   rowI
    const int32_t uROWJ = 171008;   // 4096   rowJ = GRP*kpad + 512 槽 padding（≤ 1024 int32）
    const int32_t uMKB  = 175104;   // 128    静态重排掩码（GRP*kpad 位）
    const int32_t uPK32 = 175232;   // 2048   压缩后 int32 暂存
    const int32_t uPK64 = 177280;   // 4096   压缩后 int64 暂存
    const int32_t uYI   = 181376;   // 256    y 分块
    const int32_t uRID  = 181632;   // 2048   [v2046] rowI 静态斜坡 rid[GRP*kpad]（rid[t*kpad+s] = t）
    const int32_t uEnd  = 183680;   // 183680 < 188 KB（192512 B），余 8832 B
    static_assert(uEnd <= 188 * 1024, "v2046 UB budget violated");
    //   布局自检：相邻槽首尾相接 + 每个基址都是 32 B 的整数倍（32 B 写粒度，AGENTS §4 第 1 条）
    static_assert((uIXI & 31) == 0 && uIXI + 8192  == uC0,  "v2046 layout: ixi");
    static_assert((uC0  & 31) == 0 && uC0  + 32768 == uC1,  "v2046 layout: c0");
    static_assert((uC1  & 31) == 0 && uC1  + 32768 == uRAW, "v2046 layout: c1");
    static_assert((uRAW & 31) == 0 && uRAW + 32768 == uIXC, "v2046 layout: raw");
    static_assert((uIXC & 31) == 0 && uIXC + 16384 == uT1,  "v2046 layout: ixc/ymap");
    static_assert((uT1  & 31) == 0 && uT1  + 8192  == uX0R, "v2046 layout: tmp1");
    static_assert((uX0R & 31) == 0 && uX0R + 16384 == uX1R, "v2046 layout: x0r");
    static_assert((uX1R & 31) == 0 && uX1R + 16384 == uD2,  "v2046 layout: x1r");
    static_assert((uYI  & 31) == 0 && uYI  + 256   == uRID, "v2046 layout: yi");
    static_assert((uRID & 31) == 0 && uRID + 2048  == uEnd, "v2046 layout: rid");'''

NEW_IXI_DECL = '''    LocalTensor<int32_t> ixi (TPosition::VECCALC, uIXI, 2048u);   // [v2046] 2048 槽（原 alN，最多 8192）'''

NEW_IXI_BUILD = '''    //    [v2046] 长度收到 2048 槽：残差路的 `GatherMask` 最多用 `S ≤ 2048`，慢路 `u0 ≥ 4` 的块
    //    改成"源恒从 ixi[0] 取 + 事后 Adds(u0*512) 补全局 j"（见慢路注释）⇒ 表尾不再需要。
    const uint32_t ixn = ((uint32_t)alN < 2048u) ? (uint32_t)alN : 2048u;
    for (int32_t j = 0; j < 8; ++j) { ixi.SetValue((uint32_t)j, j); }
    PipeBarrier<PIPE_ALL>();
    for (uint32_t sp = 8u; sp < ixn; sp <<= 1) {
        const uint32_t cnt = ((ixn - sp) < sp) ? (ixn - sp) : sp;
        const int32_t  c8  = (int32_t)((cnt + 7u) & ~7u);
        Adds(ixi[sp], ixi, (int32_t)sp, c8);
        PipeBarrier<PIPE_V>();
    }'''

NEW_NEWFACES = '''    //   ===== [v2046 · 唯一变量] 三块静态面（都是"组外铺一次、全组复用"）=====
    //     `x0r/x1r` = x0/x1 前 512 点的 8 段广播面：`x0r[t*512+p] = c0[p]`；
    //     `ymap`    = y 的**字节**偏移表：`ymap[t*512+p] = t*DD*4`；
    //     `rid`     = rowI 的静态斜坡：`rid[t*kpad+s] = t`。
    LocalTensor<float>   x0r (TPosition::VECCALC, uX0R, 4096);
    LocalTensor<float>   x1r (TPosition::VECCALC, uX1R, 4096);
    LocalTensor<int32_t> ymap(TPosition::VECCALC, uIXC, 4096);            // 载入后 ixc 死亡 ⇒ 原地复用
    LocalTensor<uint32_t> ymapU = ymap.template ReinterpretCast<uint32_t>();  // Gather 的偏移表视图
    LocalTensor<int32_t> rid (TPosition::VECCALC, uRID, (uint32_t)(GRP * kpad));'''

NEW_D2B_BLOCK = '''    //   ===== [v2046 · 唯一变量] `Tb = 8` 批量预扫：**Gather 广播 y + 静态斜坡写 rowI** =====
    //   血统 v2000/v2031 的批量骨架不动（8 查询 × 512 lane = 4096 lane、整批 1 次 `CompareScalar`、
    //   `GatherMask` 直落 `rowJ`、`selv` 判据），只换掉两处"每查询一次"的固定开销：
    //     ① 原 `8×Adds(d2b[t*512], c0, -y0v[t], 512)` + `8×Adds(ttb[t*512], c1, -y1v[t], 512)`
    //        （16 条向量调用 + 16 次 `yi.GetValue` 标量读）⇒ 2 条 `Gather(4096)` + 2 条 `Sub(4096)`：
    //        `ymap` 第 t 段恒为 `t*DD*4` ⇒ 一条 `Gather` 的 4096 lane 就是
    //        `[y0(q0)×512, y0(q1)×512, …]`；`baseAddr = 4` 把同一张表平移到 y1（元素 = `yi[qb*DD+2t+1]`）。
    //        再与组外预铺的 `x0r` 做 `Sub` ⇒ 与原 `Adds(c0, -y0v)` **逐位同**（`a−b` 与 `a+(−b)` 同一舍入）。
    //     ② 原"每条命中查询 1 次 `Duplicate(rowI[rof], qg+qb+t, kpad)`"⇒ 每批 1 条
    //        `Adds(rowI[qb*kpad], rid[qb*kpad], qg, 8*kpad)`：第 t 行 = `qg+qb+t`，与逐条 `Duplicate` 逐位同。
    //   ⇒ 每 8 条查询的**发射条数** 32 → 9（不含 `GatherMask`）；**lane 工作量** 24576 → 32768
    //      （`Sub` 要读 x0r/x1r 两张 16 KB 面）。净收益只有真机能定：`[UNVERIFIED]`（见 NOTES §3）。
    //   暂存仍是零新增：`d2b`/`ttb` 复用载入期死亡的 `uRAW`（32768 B = 8192 float）；
    //   `x0r/x1r` 是本次切出的两块 16 KB 面，`ymap` 复用死亡后的 `uIXC`，`rid` 用 `uRID`；
    //   `uEnd` = 183680 < 192512 ⇒ 余 8832 B。
    LocalTensor<float>   d2b (TPosition::VECCALC, uRAW,         4096);
    LocalTensor<float>   ttb (TPosition::VECCALC, uRAW + 16384, 4096);'''

NEW_PRESET = '''    //   ===== [v2046 · 唯一变量] 组外一次铺好三张静态面（预扫窗口恒为前 512 点 ⇒ 与查询无关）=====
    //   ① `x0r/x1r`：批量预扫的扫描窗就是 `[0,512)`，8 条查询共用同一段 `c0/c1[0..511]` ⇒
    //      8 段逐段复制同一份。用 `Muls(...,1.0f,512)` 而不是 `Adds(...,0.0f,...)`：`1.0` 乘法对
    //      ±0 / inf / NaN 都**逐位保持**，`+0.0` 会把 `-0.0` 洗成 `+0.0`（本例距离不受影响，但没必要留隐患）。
    //      本仓没有 UB→UB `DataCopy` 的既证先例（AGENTS §0.5 第 5 条）⇒ 用既证的 `Muls` 当拷贝。
    //   ② `ymap`：`t*DD*4` 是**字节**偏移 —— `Gather` 的 srcOffset 与 srcBaseAddr 都在字节域
    //      （`refs/others/.../linalg_pinv.cpp:63/67`；本臂载入期的 `ixc` 也是同一口径）。
    //   ③ `rid`：批量档只需再 `Adds(+qg)` 就得到逐行查询号。
    //   三张面只依赖 `kpad/DD`，与 `gb` 无关 ⇒ 放在组循环外，每组零成本。
    {
        for (int32_t t = 0; t < 8; ++t) {
            Muls(x0r[t * 512u], c0, 1.0f, 512u);
            Muls(x1r[t * 512u], c1, 1.0f, 512u);
            Duplicate(ymap[t * 512u], (int32_t)(t * (int32_t)(DD * 4)), 512u);
        }
        PipeBarrier<PIPE_V>();
        for (int32_t t = 0; t < GRP; ++t) {
            Duplicate(rid[(uint32_t)(t * kpad)], (int32_t)t, (uint32_t)kpad);
        }
        PipeBarrier<PIPE_ALL>();
    }
'''

NEW_BATCH8 = '''        for (; qb + 8 <= gn; qb += 8) {
            //   ===== [v2046 · 唯一变量] 8 条查询的 y 广播 = 2 条 `Gather(4096)` =====
            Gather(d2b, yi[(uint32_t)(qb * DD)], ymapU, 0u, 4096u);
            PipeBarrier<PIPE_V>();
            Sub(d2b, x0r, d2b, 4096u);          // x0r 已按同一 8 段广播面预铺好
            PipeBarrier<PIPE_V>();
            Mul(d2b, d2b, d2b, 4096u);
            PipeBarrier<PIPE_V>();
            Gather(ttb, yi[(uint32_t)(qb * DD)], ymapU, 4u, 4096u);
            PipeBarrier<PIPE_V>();
            Sub(ttb, x1r, ttb, 4096u);
            PipeBarrier<PIPE_V>();
            Mul(ttb, ttb, ttb, 4096u);
            PipeBarrier<PIPE_V>();
            Add(d2b, d2b, ttb, 4096u);
            PipeBarrier<PIPE_V>();
            CompareScalar(mkb8, d2b, a.r2, CMPMODE::LE, 4096u);
            PipeBarrier<PIPE_V>();
            //   ===== [v2031 · P1a] `GatherMask` **直接落盘 `rowJ`**，用 `selv` 取代 `tmp8` 哨兵（逐字保留）=====
            //   目标视图 = `rowJ[(qb+t)*kpad]`（长度 512）⇒ 每查询最多写 512 个 int32，
            //   越界量由 `+512` 槽 padding 兜住（`rof_max + 512 <= GRP*kpad + 512`）。
            //   串扰安全：批内按 `t` 升序写，后写者只可能污染**更后面**的行；未满 K 的查询稍后由
            //   回落路 `Duplicate(rowI/rowJ,-1,kpad)` **整行重写** ⇒ 任何被污染的行都在其写入者之后被覆盖。
            uint64_t selvV[8];
            for (int32_t t = 0; t < 8; ++t) { selvV[t] = 0; }
            for (int32_t t = 0; t < 8; ++t) {
                GatherMask(rowJ[(uint32_t)((qb + (int64_t)t) * (int64_t)kpad)], ixi,
                           mkbu[(uint32_t)(t * 16)], true, 512u, {1, 1, 0, 0}, selvV[t]);
            }
            //   ===== [v2046 · 唯一变量] rowI 静态斜坡：1 条 `Adds(8*kpad)` 代替最多 8 条 `Duplicate` =====
            //   `rid[t*kpad+s] = t` ⇒ `+qg` 之后本批第 t 行正是 `qg+qb+t`；本批未命中的行由回落路重写。
            Adds(rowI[(uint32_t)(qb * (int64_t)kpad)], rid[(uint32_t)(qb * (int64_t)kpad)],
                 (int32_t)qg, (uint32_t)(8 * kpad));
            PipeBarrier<PIPE_ALL>();   // 8 条查询**共用**这 1 次 V→S（`selv` 判据 + rowI/rowJ 排干）
            uint32_t bmask = 0u;
            for (int32_t t = 0; t < 8; ++t) {
                if (selvV[t] >= (uint64_t)kk32) { bmask |= (1u << (uint32_t)t); }
            }
            fastMask |= (bmask << (uint32_t)qb);
            PipeBarrier<PIPE_ALL>();
        }'''

NEW_BATCH4 = '''        for (; qb + 4 <= gn; qb += 4) {
            //   [v2046] 尾组同形：4 条查询 × 512 lane = 2048 lane（算术与满批逐字同）
            Gather(d2b, yi[(uint32_t)(qb * DD)], ymapU, 0u, 2048u);
            PipeBarrier<PIPE_V>();
            Sub(d2b, x0r, d2b, 2048u);
            PipeBarrier<PIPE_V>();
            Mul(d2b, d2b, d2b, 2048u);
            PipeBarrier<PIPE_V>();
            Gather(ttb, yi[(uint32_t)(qb * DD)], ymapU, 4u, 2048u);
            PipeBarrier<PIPE_V>();
            Sub(ttb, x1r, ttb, 2048u);
            PipeBarrier<PIPE_V>();
            Mul(ttb, ttb, ttb, 2048u);
            PipeBarrier<PIPE_V>();
            Add(d2b, d2b, ttb, 2048u);
            PipeBarrier<PIPE_V>();
            CompareScalar(mkb8, d2b, a.r2, CMPMODE::LE, 2048u);
            PipeBarrier<PIPE_V>();
            uint64_t selv4[4];
            for (int32_t t = 0; t < 4; ++t) { selv4[t] = 0; }
            for (int32_t t = 0; t < 4; ++t) {
                GatherMask(rowJ[(uint32_t)((qb + (int64_t)t) * (int64_t)kpad)], ixi,
                           mkbu[(uint32_t)(t * 16)], true, 512u, {1, 1, 0, 0}, selv4[t]);
            }
            Adds(rowI[(uint32_t)(qb * (int64_t)kpad)], rid[(uint32_t)(qb * (int64_t)kpad)],
                 (int32_t)qg, (uint32_t)(4 * kpad));
            PipeBarrier<PIPE_ALL>();
            uint32_t bmask4 = 0u;
            for (int32_t t = 0; t < 4; ++t) {
                if (selv4[t] >= (uint64_t)kk32) { bmask4 |= (1u << (uint32_t)t); }
            }
            fastMask |= (bmask4 << (uint32_t)qb);
            PipeBarrier<PIPE_ALL>();
        }'''

NEW_SLOW = '''                    //   ===== [v2046] `ixi` 只到 2048 槽 ⇒ 慢路 `u0 ≥ 4` 不能再"源同步偏移" =====
                    //   源恒从 `ixi[0]` 取（= 块内 j），压实后把前 `nh` 项 `+u0*512` 还原成全局 j。
                    //   `Adds` 的落点最多 32 lane（`nh ≤ kk-h ≤ 32`）并按 8 槽取整 ⇒ 一次 32 B 写；
                    //   `u0 == 0` 时不动（块的 j 本身就是全局 j）。
                    GatherMask(tmp1, ixi, mkw[(uint32_t)(u0 * 16)], true, cnt, {1, 1, 0, 0}, selv);
                    int32_t nh = (int32_t)selv;
                    if (nh > (kk32 - h)) { nh = kk32 - h; }
                    if (u0 > 0 && nh > 0) {
                        PipeBarrier<PIPE_V>();
                        Adds(tmp1, tmp1, (int32_t)(u0 * 512), (uint32_t)((nh + 7) & ~7));
                    }
                    PipeBarrier<PIPE_ALL>();'''


def main():
    if md5(os.path.join(PARENT, 'op_kernel', 'radius.cpp')) != PARENT_MD5:
        raise SystemExit('父包 op_kernel/radius.cpp 的 md5 与登记值不符（父包被动过？）')
    with io.open(os.path.join(PARENT, 'op_kernel', 'radius.cpp'), encoding='utf-8', newline='') as f:
        src = f.read()
    if '\r' in src:
        raise SystemExit('父包不是 LF-only')
    lines = src.split('\n')

    # ---- 定锚（全部唯一）----
    i_layout0 = find(lines, '// ---- UB 布局（最坏情形 n=8192 / kk=32，uEnd = 175.5 KB < 188 KB）----')
    i_layout1 = find(lines, 'static_assert(uEnd <= 188 * 1024, "v1970 UB budget violated");')
    i_ixidecl = find(lines, 'LocalTensor<int32_t> ixi (TPosition::VECCALC, uIXI, (uint32_t)alN);')
    i_ixi0 = find(lines, '// 1. 恒等表 ixi：8 个种 + 10 轮倍长 Adds（在真机上验过的那一版，v719）')
    i_ixi1 = find(lines, 'for (uint32_t sp = 8u; sp < (uint32_t)alN; sp <<= 1) {')
    i_ixi2 = find_close(lines, i_ixi1, 4)
    i_tmp0 = find(lines, 'LocalTensor<int32_t> tmp0(TPosition::VECCALC, uT0, 2048);')
    i_v2000 = find(lines, '//   ===== [v2000 · 零新增 UB] `Tb = 8` 批量 512 档用的 **4096 lane** 暂存 =====')
    i_tmp8 = find(lines, 'LocalTensor<int32_t> tmp8(TPosition::VECCALC, uT0,          4096);')
    i_yi = find(lines, 'LocalTensor<float>   yi  (TPosition::VECCALC, uYI, (uint32_t)(GRP * DD));')
    i_grp = find(lines, '// 4. 逐组（GRP 条查询）滚动：y 分块 DMA → 逐查询阶梯早退 → 压缩落盘')
    i_b8 = find(lines, 'for (; qb + 8 <= gn; qb += 8) {')
    i_b8e = find_close(lines, i_b8, 8)
    i_b4 = find(lines, 'for (; qb + 4 <= gn; qb += 4) {')
    i_b4e = find_close(lines, i_b4, 8)
    i_tailc = find(lines, '//   ---- 末组残留 `gn % 8 ∈ [4, 8)`：仍走 v1994 的 `Tb = 4` 一批（**逐字未改**，只换 `tmp1`→`tmp8`）----')
    i_s0 = find(lines, '// 注意：掩码与源**同步偏移** —— 掩码从 mkw[u0*16] 位起、源从 ixi[u0*512] 起', exact=False)
    i_s1 = find(lines, 'if (nh > (kk32 - h)) { nh = kk32 - h; }')

    edits = [
        # (start, end_inclusive, replacement_lines)
        (i_layout0, i_layout1, NEW_LAYOUT.split('\n')),
        (i_ixidecl, i_ixidecl, NEW_IXI_DECL.split('\n')),
        (i_ixi0, i_ixi2, NEW_IXI_BUILD.split('\n')),
        (i_tmp0, i_tmp0, []),
        (i_v2000, i_tmp8, NEW_D2B_BLOCK.split('\n')),
        (i_yi, i_yi, lines[i_yi: i_yi + 1] + NEW_NEWFACES.split('\n')),
        (i_grp, i_grp, NEW_PRESET.split('\n') + lines[i_grp: i_grp + 1]),
        (i_b8, i_b8e, NEW_BATCH8.split('\n')),
        (i_tailc, i_b4e, NEW_BATCH4.split('\n')),
        (i_s0, i_s1, NEW_SLOW.split('\n')),
    ]
    # 逆序套用，行号不互相干扰；同时查重叠
    edits.sort(key=lambda e: -e[0])
    prev = len(lines) + 1
    for st, en, new in edits:
        if en >= prev:
            raise SystemExit('区间重叠：%d..%d（上一个起点 %d）' % (st, en, prev))
        prev = st
        lines[st: en + 1] = new

    out = '\n'.join(lines)
    if '\r' in out:
        raise SystemExit('产出含 CR')
    if '(float)(<unsigned>' in out:
        raise SystemExit('出现 (float)(无符号) 强转')
    c_x0r = out.count('Muls(x0r[')
    c_x1r = out.count('Muls(x1r[')
    c_g0 = out.count('Gather(d2b, yi[')
    c_g1 = out.count('Gather(ttb, yi[')
    c_ri = out.count('Adds(rowI[')
    if c_x0r != 1 or c_x1r != 1:
        raise SystemExit('新面铺表锚点数量不对 x0r=%d x1r=%d' % (c_x0r, c_x1r))
    if c_g0 != 2 or c_g1 != 2:
        raise SystemExit('Gather 广播锚点数量不对 d2b=%d ttb=%d' % (c_g0, c_g1))
    if c_ri != 3:   # 2 处代码 + 1 处注释里的同名示例
        raise SystemExit('rowI 斜坡锚点数量不对 %d' % c_ri)
    #   残留检查只在 `RadiusUbDirect` 函数体内做（别的臂里合法的同名局部量/注释不算），
    #   而且只查**代码形态**（新注释里会引用旧写法做对比，不能误伤）。
    u0i = out.index('__aicore__ inline bool RadiusUbDirect(')
    u1i = out.index('__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a, int64_t qs0', u0i)
    arm = out[u0i:u1i]
    bad = [t for t in ('Adds(d2b[t * 512u], c0, -y0v[t]', 'Adds(ttb[t * 512u], c1, -y1v[t]',
                       'ixi[(uint32_t)(u0 * 512)]', 'Duplicate(tmp8',
                       'Duplicate(rowI[rof8', 'Duplicate(rowI[rof4',
                       'LocalTensor<int32_t> tmp8', 'LocalTensor<int32_t> tmp0',
                       'yi.GetValue((uint32_t)((qb + t) * DD)') if t in arm]
    if bad:
        keep = [l for l in arm.split('\n') if any(t in l for t in bad)]
        raise SystemExit('RadiusUbDirect 内旧代码锚点残留 %r：\n%s' % (bad, '\n'.join(keep[:8])))

    # ---- 落包 ----
    os.makedirs(os.path.join(PKG, 'op_host'), exist_ok=True)
    os.makedirs(os.path.join(PKG, 'op_kernel'), exist_ok=True)
    for rel in KEEP:
        shutil.copyfile(os.path.join(PARENT, rel), os.path.join(PKG, rel))
    kpath = os.path.join(PKG, 'op_kernel', 'radius.cpp')
    with io.open(kpath, 'w', encoding='utf-8', newline='\n') as f:
        f.write(out)

    tot = 0
    print('== v2046-c6-brcb 生成完成 ==')
    for dirpath, _dirs, files in os.walk(PKG):
        for fn in sorted(files):
            p = os.path.join(dirpath, fn)
            sz = os.path.getsize(p)
            tot += sz
            with io.open(p, encoding='utf-8', newline='') as f:
                crlf = f.read().count('\r')
            print('  %-28s %8d B  md5 %s  CR=%d' % (
                os.path.relpath(p, PKG).replace('\\', '/'), sz, md5(p), crlf))
    print('4 文件合计 %d B（限 390000 B）%s' % (tot, 'OK' if tot < 390000 else 'FAIL'))
    if tot >= 390000:
        raise SystemExit('源码超 390 KB')
    print('父包 kernel md5 %s（登记 %s）' % (md5(os.path.join(PARENT, 'op_kernel', 'radius.cpp')), PARENT_MD5))


if __name__ == '__main__':
    main()
