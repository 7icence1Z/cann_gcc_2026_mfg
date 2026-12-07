# -*- coding: utf-8 -*-
r"""v1880-c4deep 生成器：从父包 v1791-small-direct-gm 整目录复制后，打 3 个机制补丁。

唯一输入 = `ops/radius/v1791-small-direct-gm/op_kernel/radius.cpp`（只读）
唯一输出 = `ops/radius/v1880-c4deep/op_kernel/radius.cpp`（LF，newline='\n'）

三个机制（各自一个编译期开关，四种组合都成立）：
  C4_DIMILP=1  RadiusCellExact 热循环按维解耦（dist←dim0 / term←dim1 / work←dim2）
  C4_BATCHVS=1 rem 条查询的 counts/rows/ys 标量读提到任何向量 op 之前（一次排空）
  C4_NC256=0   c4 格数 80→256（备份形态，本发不启用）

用法: python -X utf8 -B build\v1880_c4deep\mk_v1880.py
"""
import hashlib
import io
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
PARENT = os.path.join(ROOT, 'ops', 'radius', 'v1791-small-direct-gm', 'op_kernel', 'radius.cpp')
MINE = os.path.join(ROOT, 'ops', 'radius', 'v1880-c4deep', 'op_kernel', 'radius.cpp')

# ---------------------------------------------------------------- 补丁 1：宏
ANCHOR_UB = 'struct RadiusCellUB {'
MACROS = r"""// ===== [v1880-c4deep] 三个机制开关（默认只开机制三 + 机制二前半；机制一是备份）=====
//   每个开关都**独立可关**，关掉即回到父包逐字节行为（`#else` 支保留父包原文）：
//     C4_DIMILP=1  RadiusCellExact 热循环按维解耦（dist/term/work 三块），链深 1+2D → 3/4
//     C4_BATCHVS=1 组内 rem 条查询的 counts/rows/ys 标量读一次性排空（GatherMask 计数仍逐条）
//     C4_NC256=0   c4 格数 80→256（备份形态，本发不启用；见 NOTES.md §机制一）
//   ⚠️ 三个宏全部是**编译期**常量，不进 tiling、不进 GM、不新增 workspace。
#ifndef C4_DIMILP
#define C4_DIMILP 1
#endif
#ifndef C4_BATCHVS
#define C4_BATCHVS 1
#endif
#ifndef C4_NC256
#define C4_NC256 0
#endif

"""

# ---------------------------------------------------------------- 补丁 2：热循环
OLD_EXACT = """        int hitCnt = 0;
        int hitQq[8];
        int64_t hitI[8];
        for (int qq = 0; qq < rem; ++qq) {
            const int q = q0 + qq;
            int count = u.counts.GetValue(q);
            if (count == a.k) { continue; }
            int64_t i = epoch + u.rows.GetValue(first+q);
            for (int d=0; d<DD; ++d) {
                auto v = d ? u.term : u.dist;
                Adds(v, u.packed(d), -u.ys.GetValue(d*512+q), al);
                PipeBarrier<PIPE_V>();
                Mul(v,v,v,al);
                PipeBarrier<PIPE_V>();
                if (d) { Add(u.dist,u.dist,v,al); PipeBarrier<PIPE_V>(); }
            }
            CompareScalar(u.mask,u.dist,a.r2,CMPMODE::LE,al);
            PipeBarrier<PIPE_V>();
            uint64_t nh = 0;
            GatherMask(u.hits, u.packed(3).ReinterpretCast<int32_t>(), u.mask.ReinterpretCast<uint32_t>(),
                       true,(uint32_t)used,{1,1,0,0},nh);
            PipeBarrier<PIPE_ALL>();
            PipeBarrier<PIPE_ALL>();
"""

NEW_EXACT = """        int hitCnt = 0;
        int hitQq[8];
        int64_t hitI[8];
#if C4_BATCHVS
        // ===== [v1880-c4deep · 机制二/前半] rem 条查询的 3 类 V→S 标量读**一次性排空** =====
        //   父包：每条查询在向量 op 之间夹 `2+DD` 次 `GetValue`（counts / rows / ys×DD），
        //   每一次都可能踩在上一批向量 op 的 drain 上 ⇒ 每查询 `2+DD` 个同步点。
        //   现在：把 rem 条查询的这三类读全部提到**任何向量 op 之前**，读与读之间无依赖
        //   ⇒ 组内只剩 1 次排空。`nh`（GatherMask 计数回读）**不合并**：那要求每条查询一块
        //   独立目的缓冲，最坏 `rem×used×4 B = 8×4096×4 = 128 KiB`，本结构 UB 只剩 ~15 KiB
        //   （见 NOTES.md §UB 账）⇒ 结构上放不下，本发只做零新增 UB 的前半。
        //   语义等价：被 `cnts[qq] == a.k ⇒ continue` 跳过的那几条查询现在也多做了一次
        //   `rows`/`ys` 的**纯读**（无副作用、不写任何字节）⇒ 输出逐字节不变。
        int     cnts[8];
        int64_t iarr[8];
        float   ysarr[8][3];
        for (int qq = 0; qq < rem; ++qq) {
            const int q = q0 + qq;
            cnts[qq] = u.counts.GetValue((uint32_t)q);
            iarr[qq] = epoch + u.rows.GetValue((uint32_t)(first + q));
            for (int d = 0; d < DD; ++d) { ysarr[qq][d] = u.ys.GetValue((uint32_t)(d * 512 + q)); }
        }
#endif
        for (int qq = 0; qq < rem; ++qq) {
            const int q = q0 + qq;
#if C4_BATCHVS
            int count = cnts[qq];
            if (count == (int)a.k) { continue; }
            int64_t i = iarr[qq];
#else
            int count = u.counts.GetValue(q);
            if (count == a.k) { continue; }
            int64_t i = epoch + u.rows.GetValue(first+q);
#endif
#if C4_DIMILP
#if C4_BATCHVS
            const float y0 = ysarr[qq][0];
            const float y1 = (DD > 1) ? ysarr[qq][1] : 0.0f;
            const float y2 = (DD > 2) ? ysarr[qq][2] : 0.0f;
#else
            const float y0 = u.ys.GetValue(q);
            const float y1 = (DD > 1) ? u.ys.GetValue(512 + q) : 0.0f;
            const float y2 = (DD > 2) ? u.ys.GetValue(1024 + q) : 0.0f;
#endif
            // ===== [v1880-c4deep · 机制三] 按维解耦，释放 D 路 ILP =====
            //   父包所有维共用同一块 `v`（`d ? u.term : u.dist`）⇒ d=1/d=2 都写 `term`，
            //   而 d=1 的 `Add(dist,dist,term)` 要读它 ⇒ **WAR 危险**逼出串行 ⇒ 链深 1+2D。
            //   这里 dim0→dist、dim1→term、dim2→work，三块互不相交。`RadiusCellUB` L1458-1461：
            //   三块各 `capacity`(=4096) float ⇒ **零新增 UB**（c5 的 al=4032 也放得下）。
            //   `hits` 与 `work` 同址，但 `work` 在本层已被最后的 `Add` 吃干、`GatherMask`
            //   在其后才写 —— 与 `RadiusCellUB` L1455 的原注释
            //   "The gathered IDs can reuse work after the compare." 一致。
            //   ⚠️ **顺序锁死**（改动禁区）：`u.hits` 与 `u.work` 同址 ⇒ 任何把 `GatherMask`
            //   提前到"两步/一步树形 `Add`"之前、或把 `Add(dist,dist,work)` 挪到 `GatherMask`
            //   之后的改动，都会**静默**踩掉 dim2 的距离（`hits` 只坐下标，错了也不会 WA）
            //   ⇒ 顺序必须是：`Add(dist,dist,work)` → `PIPE_V` → `CompareScalar` → `PIPE_V`
            //   → `GatherMask`。禁止改动此序。
            //   ⇒ 链深 D=2: Adds→Mul→Add = 3；D=3: Adds→Mul→Add→Add = 4。
            Adds(u.dist, u.packed(0), -y0, al);
            if (DD > 1) { Adds(u.term, u.packed(1), -y1, al); }
            if (DD > 2) { Adds(u.work, u.packed(2), -y2, al); }
            PipeBarrier<PIPE_V>();
            Mul(u.dist, u.dist, u.dist, al);
            if (DD > 1) { Mul(u.term, u.term, u.term, al); }
            if (DD > 2) { Mul(u.work, u.work, u.work, al); }
            PipeBarrier<PIPE_V>();
            if (DD == 3) {
                Add(u.dist, u.dist, u.term, al);
                PipeBarrier<PIPE_V>();
                Add(u.dist, u.dist, u.work, al);
            } else {
                Add(u.dist, u.dist, u.term, al);
            }
            PipeBarrier<PIPE_V>();
#else
            for (int d=0; d<DD; ++d) {
                auto v = d ? u.term : u.dist;
                Adds(v, u.packed(d), -u.ys.GetValue(d*512+q), al);
                PipeBarrier<PIPE_V>();
                Mul(v,v,v,al);
                PipeBarrier<PIPE_V>();
                if (d) { Add(u.dist,u.dist,v,al); PipeBarrier<PIPE_V>(); }
            }
#endif
            CompareScalar(u.mask,u.dist,a.r2,CMPMODE::LE,al);
            PipeBarrier<PIPE_V>();
            uint64_t nh = 0;
            GatherMask(u.hits, u.packed(3).ReinterpretCast<int32_t>(), u.mask.ReinterpretCast<uint32_t>(),
                       true,(uint32_t)used,{1,1,0,0},nh);
            // [v1880-c4deep] 父包这里连写两道 `PipeBarrier<PIPE_ALL>()`（L1600/L1601）。
            //   机制三开了只留一道：一道已覆盖"`GatherMask` 的向量写 → 标量读 `ids`"，
            //   第二道是纯重复。机制三关掉时保留两道 = 与父包逐字节同。
#if C4_DIMILP
            PipeBarrier<PIPE_ALL>();
#else
            PipeBarrier<PIPE_ALL>();
            PipeBarrier<PIPE_ALL>();
#endif
"""

# ---------------------------------------------------------------- 补丁 3：格数
OLD_NC = """    const int nc = (a.n > 32768) ? 40 : 80;
    int width[3];
    if (DD == 3) { width[0]=5; width[1]=4; width[2]=(nc==40)?2:4; }
    else if (nc == 80) { width[0]=10; width[1]=8; width[2]=1; }  // [v1760] 10x8 方正网格替换 16x5 细长条（v1753 真机实证 c4 -10.6 µs）
    else         { width[0]=8; width[1]=5; width[2]=1; }
"""

NEW_NC = """#if C4_NC256
    // ===== [v1880-c4deep · 机制一（备份，默认关）] c4 的格数 80 → 256 =====
    //   门按 **m** 而不是按 n：c5 的 n 也 > 32768（仍走 40）；c3 的 n 与 c4 同档但
    //   `armWorth` 为负（m≈1500~1800，见 L2091 的价差判据）⇒ 根本进不了本臂；c1/c7 的 m=75 同理。
    //   `used = (n/nc)·(1+2r/c)^D`、`c = L/nc^(1/D)` ⇒ nc 大 3.2× 时候选 lane 显著下降，
    //   代价是点扫描遍数 ∝ ceil(nc/40) 从 2 涨到 7。⚠️ 本发**不启用**（只验机制二/三）。
    const int nc = (a.n > 32768) ? 40 : ((a.m > 8000) ? 256 : 80);
#else
    const int nc = (a.n > 32768) ? 40 : 80;
#endif
    int width[3];
#if C4_NC256
    if (nc == 256) {
        //   每维 width 必须 ≤ 16（`cuts[3][16]` 用 b ≤ width−1、`freq[16]` 同界）：
        //   D=2 → 16×16×1 = 256；D=3 → 8×8×4 = 256（z 仍留 4 段，不退化成一维薄片）。
        if (DD == 2) { width[0]=16; width[1]=16; width[2]=1; }
        else         { width[0]=8;  width[1]=8;  width[2]=4; }
    } else
#endif
    if (DD == 3) { width[0]=5; width[1]=4; width[2]=(nc==40)?2:4; }
    else if (nc == 80) { width[0]=10; width[1]=8; width[2]=1; }  // [v1760] 10x8 方正网格替换 16x5 细长条（v1753 真机实证 c4 -10.6 µs）
    else         { width[0]=8; width[1]=5; width[2]=1; }
"""


def one(text, old, new, tag):
    n = text.count(old)
    if n != 1:
        raise SystemExit('锚点命中 %d 次（应为 1）: %s' % (n, tag))
    return text.replace(old, new, 1)


def main():
    with io.open(PARENT, encoding='utf-8') as f:
        src = f.read()
    if '\r' in src:
        raise SystemExit('父包里有 CR，先查编码')
    out = src
    out = one(out, ANCHOR_UB, MACROS + ANCHOR_UB, '宏块')
    out = one(out, OLD_EXACT, NEW_EXACT, 'RadiusCellExact 热循环')
    out = one(out, OLD_NC, NEW_NC, 'nc/width')
    with io.open(MINE, 'w', encoding='utf-8', newline='\n') as f:
        f.write(out)
    for tag, p in (('parent', PARENT), ('mine', MINE)):
        b = open(p, 'rb').read()
        print('%-7s %8d B  crlf=%d  lines=%d  md5=%s'
              % (tag, len(b), b.count(b'\r\n'), b.count(b'\n'), hashlib.md5(b).hexdigest()))
    return 0


sys.exit(main())
