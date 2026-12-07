# -*- coding: utf-8 -*-
"""[v779-taildma] cells 臂尾部空槽：逐槽标量 GM 存 -> 常驻 `-1` 铺底区 + 2 次 DataCopyPad。

血统 `v776-pairgrid`；唯一变量是 `RadiusCellGroup` 末尾那段 `for (j=cnt; j<k; ++j) o0[..]=-1`。

依据（`2_roxy/qianyucloud/DECOMP_1124.md`，千域云 cells 臂实测）：判题密度下**标量写回 56%**，
其中 84% 是尾部空槽（≈54 槽 × 2 = **108 次标量 GM 存/查询**，≈24 cycle/次 ⇒ ≈2.6k cycle/查询纯写回）。
v649/v650 两次负结果改的是 `RadiusGridScan` 的 `!bs` 回退路径（c4/c5 根本不走），**从未碰过本函数**。

对齐（满足后才是 32 B 整数倍，两份都对齐）：
  · 本臂入口已闸 `a.k % 8 == 0` ⇒ 行基址 `slot*8 B` 恒 64 B 对齐；`o1 = o0 + m*k*8`，`k%8 ⇒ m*k%4==0`
    故 o1 至少与 o0 同对齐（入口另闸 64 B）；
  · 尾部起点上取到 4 槽（32 B）边界 ⇒ `(slot+st)*8 % 32 == 0`、`rem%4==0 ⇒ rem*8 % 32 == 0`；
  · 铺底区基址 178*1024 = 182272 B（% 32 == 0），容量 2048 int32 = 1024 槽 ⇒ `a.k > 1024` 直接 fail-closed。

用法: python -X utf8 -B build/cloud24_mk779.py
"""
import hashlib
import pathlib
import shutil
import sys

BASE = "v776-pairgrid"
NEW = "v779-taildma"

A_STRUCT = """    LocalTensor<int32_t> counts{TPosition::VECCALC, 170*1024+6144, 512};
};
"""
S_STRUCT = """    LocalTensor<int32_t> counts{TPosition::VECCALC, 170*1024+6144, 512};
    // [v779] 常驻 `-1` 铺底区：尾部空槽一次 DMA 出去，不再逐槽标量存储。
    //   178*1024 = 182272 B（32 B 对齐），2048 int32 = 1024 个 int64 槽；其上界 190464 <= 192512。
    LocalTensor<int32_t> stage{TPosition::VECCALC, 178*1024, 2048};
};
"""

A_GATE = "    if (a.m<512 || a.m>65536 || a.n<1024 || a.n>0x1000000 || a.k<=0 || (a.k&7) ||\n"
S_GATE = "    if (a.m<512 || a.m>65536 || a.n<1024 || a.n>0x1000000 || a.k<=0 || (a.k&7) || a.k>1024 ||\n"

A_INIT = """    for (int span=8; span<u.slab; span*=2) {
        Adds(u.serial[span],u.serial,(float)span,span);
        PipeBarrier<PIPE_V>();
    }
"""
S_INIT = """    for (int span=8; span<u.slab; span*=2) {
        Adds(u.serial[span],u.serial,(float)span,span);
        PipeBarrier<PIPE_V>();
    }
    // ===== [v779 · 本包唯一变量] 铺底区：整块填 int32 -1（int64 的 -1 = 两个 -1 半字）=====
    //   只用真机证过的形态：`Duplicate(int32, 常量 -1, n)`（v626 8/8 Pass 的同一条指令）。
    //   填一次、全程复用：每查询的尾部 DMA 只从这里读，内容恒 -1 ⇒ 每查询 0 条向量指令。
    Duplicate(u.stage, (int32_t)-1, (uint32_t)2048);
    SetFlag<HardEvent::V_S>(0);
    WaitFlag<HardEvent::V_S>(0);
    SetFlag<HardEvent::S_MTE3>(0);      // 铺底（标量/向量写完）-> MTE3 可读
    WaitFlag<HardEvent::S_MTE3>(0);
"""

A_TAIL = """    for (int q=0; q<nq; ++q) {
        int64_t slot=(epoch+u.rows.GetValue(first+q))*a.k;
        for (int64_t j=u.counts.GetValue(q); j<a.k; ++j) { a.o0[slot+j]=-1; a.o1[slot+j]=-1; }
    }
"""
S_TAIL = """    // ===== [v779 · 本包唯一变量] 尾部空槽：逐槽标量 GM 存 -> 常驻铺底区 + 2 次 DataCopyPad =====
    //   区间 [cnt, k) 全部写 (-1,-1)：先按原样标量写掉 [cnt, st) 这 0~3 槽（st = cnt 上取到 4 槽边界，
    //   让后面 DMA 的 GM 基址与长度同时落成 32 B 整数倍），再把 [st, k) 用两次 `DataCopyPad` 整段写掉。
    //   写出内容与原逐槽写**逐字节相同**；顺序也与原来一致（本函数末尾，命中已全部落完）。
    //   无数据依赖：铺底区自初始化后不再改 ⇒ 连发 DMA 之间只有读-读，不需要额外 flag；
    //   收尾的 `PipeBarrier<PIPE_ALL>`（RadiusQueryCells 末尾）负责等 MTE3 排空。
    GlobalTensor<int64_t> gw0;
    GlobalTensor<int64_t> gw1;
    gw0.SetGlobalBuffer(a.o0);
    gw1.SetGlobalBuffer(a.o1);
    LocalTensor<int64_t> stg = u.stage.ReinterpretCast<int64_t>();
    for (int q=0; q<nq; ++q) {
        int64_t slot=(epoch+u.rows.GetValue(first+q))*a.k;
        const int cnt = (int)u.counts.GetValue(q);
        int st = (cnt+3)&~3;
        if (st > (int)a.k) { st = (int)a.k; }
        for (int64_t j=cnt; j<st; ++j) { a.o0[slot+j]=-1; a.o1[slot+j]=-1; }
        const int rem = (int)a.k - st;
        if (rem > 0) {
            DataCopyExtParams cp2;
            cp2.blockCount = (uint16_t)1u;
            cp2.blockLen   = (uint32_t)(rem * 8);
            cp2.srcStride  = 0u;
            cp2.dstStride  = 0u;
            cp2.rsv        = 0u;
            DataCopyPad(gw0[slot + st], stg, cp2);
            DataCopyPad(gw1[slot + st], stg, cp2);
        }
    }
    //   ⚠️ 必须排空：尾部 DMA 覆盖 [st, k)，而下一次 `RadiusCellGroup`（下一个 cell）会往同一行的
    //   [cnt, cnt') 写命中 —— 不排空就是「迟到的 -1 盖掉新命中」。512 查询一组的 DMA 总量 ≈ 0.2~0.4 µs，
    //   一次 `MTE3→S` 排空的价比它低两个量级。
    SetFlag<HardEvent::MTE3_S>(0);
    WaitFlag<HardEvent::MTE3_S>(0);
"""


DMA_BLOCK = """        const int rem = (int)a.k - st;
        if (rem > 0) {
            DataCopyExtParams cp2;
            cp2.blockCount = (uint16_t)1u;
            cp2.blockLen   = (uint32_t)(rem * 8);
            cp2.srcStride  = 0u;
            cp2.dstStride  = 0u;
            cp2.rsv        = 0u;
            DataCopyPad(gw0[slot + st], stg, cp2);
            DataCopyPad(gw1[slot + st], stg, cp2);
        }
"""
# 诊断变体（`scalar`）：只保留铺底区 Duplicate 与对齐上取，尾部仍逐槽标量写。
#   ⇒ 它对不上 = 铺底区 / UB 布局有问题；它对得上 = 问题在 DataCopyPad 落盘本身。
SCALAR_BLOCK = """        for (int64_t j=st; j<(int64_t)a.k; ++j) { a.o0[slot+j]=-1; a.o1[slot+j]=-1; }
"""


# `blocks` 模式：每 32 B 一块、块内连续、源重复读同一块（广播）。
BLOCKS_BLOCK = """        const int rem = (int)a.k - st;
        if (rem > 0) {
            DataCopyExtParams cp2;
            cp2.blockCount = (uint16_t)(rem >> 2);
            cp2.blockLen   = (uint32_t)32;
            cp2.srcStride  = 0u;
            cp2.dstStride  = (uint32_t)32;
            cp2.rsv        = 0u;
            DataCopyPad(gw0[slot + st], stg, cp2);
            DataCopyPad(gw1[slot + st], stg, cp2);
        }
"""


RMW_BLOCK = """    // ===== [v779 · 本包唯一变量] 尾部空槽：逐槽标量 GM 存 -> 整行「读回-改-写」 =====
    //   每查询 4 次 `DataCopyPad`（读 o0/o1 整行 -> UB 里把 [cnt,k) 刷 -1 -> 写回整行），
    //   行基址 `i*k*8`（`k%8==0` ⇒ 512 B 对齐）且长度恰为一整行 ⇒ 任何 512 B 向上取整都不会越界。
    GlobalTensor<int64_t> gw0;
    GlobalTensor<int64_t> gw1;
    gw0.SetGlobalBuffer(a.o0);
    gw1.SetGlobalBuffer(a.o1);
    LocalTensor<int32_t> st32 = u.stage;                          // 2048 int32 = 1024 槽
    LocalTensor<int64_t> stg = st32.ReinterpretCast<int64_t>();   // [0,k) = o0 行, [512,512+k) = o1 行
    DataCopyExtParams cr;
    cr.blockCount = (uint16_t)1u;
    cr.blockLen   = (uint32_t)(a.k * 8);
    cr.srcStride  = 0u;
    cr.dstStride  = 0u;
    cr.rsv        = 0u;
    for (int q=0; q<nq; ++q) {
        const int64_t slot=(epoch+u.rows.GetValue(first+q))*a.k;
        const int cnt = (int)u.counts.GetValue(q);
        if (cnt >= (int)a.k) { continue; }                        // 满行：一个空槽都没有
        DataCopyPad(stg,      gw0[slot], cr);                     // GM -> UB：把已写好的命中读回来
        DataCopyPad(stg[512], gw1[slot], cr);
        SetFlag<HardEvent::MTE2_V>(0);
        WaitFlag<HardEvent::MTE2_V>(0);
        int st = (cnt+3)&~3;
        if (st > (int)a.k) { st = (int)a.k; }
        for (int j=cnt; j<st; ++j) {                              // [cnt,st)：UB 标量补 0~3 槽
            st32.SetValue((uint32_t)(2*j),        -1);
            st32.SetValue((uint32_t)(2*j+1),      -1);
            st32.SetValue((uint32_t)(1024+2*j),   -1);
            st32.SetValue((uint32_t)(1024+2*j+1), -1);
        }
        const int rem = (int)a.k - st;
        if (rem > 0) {
            Duplicate(st32[2*st],        (int32_t)-1, (uint32_t)(2*rem));
            Duplicate(st32[1024+2*st],   (int32_t)-1, (uint32_t)(2*rem));
        }
        SetFlag<HardEvent::V_S>(0);
        WaitFlag<HardEvent::V_S>(0);
        SetFlag<HardEvent::S_MTE3>(0);
        WaitFlag<HardEvent::S_MTE3>(0);
        DataCopyPad(gw0[slot], stg,      cr);                      // UB -> GM：整行写回
        DataCopyPad(gw1[slot], stg[512], cr);
    }
    SetFlag<HardEvent::MTE3_S>(0);
    WaitFlag<HardEvent::MTE3_S>(0);
"""


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "dma"
    assert mode in ("dma", "scalar", "blocks", "rmw"), mode
    name = {"dma": NEW, "scalar": NEW + "-dbg", "blocks": NEW + "-blk", "rmw": NEW + "-rmw"}[mode]
    src = pathlib.Path(f"ops/radius/{BASE}")
    dst = pathlib.Path(f"ops/radius/{name}")
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    kp = dst / "op_kernel" / "radius.cpp"
    raw = kp.read_bytes()
    assert b"\r\n" not in raw
    text = raw.decode("utf-8")
    for i, (a, b) in enumerate(((A_STRUCT, S_STRUCT), (A_GATE, S_GATE),
                                (A_INIT, S_INIT), (A_TAIL, S_TAIL))):
        n = text.count(a)
        assert n == 1, f"锚点 {i} 命中 {n} 次"
        text = text.replace(a, b, 1)
    if mode != "dma":
        assert text.count(DMA_BLOCK) == 1
        text = text.replace(DMA_BLOCK, {"scalar": SCALAR_BLOCK, "blocks": BLOCKS_BLOCK,
                                         "rmw": RMW_BLOCK}[mode], 1)
    out = text.encode("utf-8")
    assert b"\r\n" not in out
    kp.write_bytes(out)
    tail = ("- 唯一变量：`RadiusCellGroup` 末尾的尾部空槽回填，逐槽标量 GM 存 -> 常驻 `-1` 铺底区"
            " + 每查询 2 次 `DataCopyPad`（另加 `RadiusQueryCells` 里一次性 `Duplicate` 铺底、"
            "入口 `a.k>1024` fail-closed 闸、`RadiusCellUB` 多一个 8 KB 槽）。\n")
    (dst / "NOTES.md").write_text(
        f"# {name}\n\n"
        f"- 血统：`{BASE}`（md5 `{hashlib.md5(raw).hexdigest().upper()}`）⇒ 本包 md5 `{hashlib.md5(out).hexdigest().upper()}`，"
        f"{len(out)} B（{len(out)-len(raw):+d}）。\n"
        f"{tail}"
        f"- 依据：`2_roxy/qianyucloud/DECOMP_1124.md` —— cells 臂在判题密度下写回占 56%，其中 84% 是尾部空槽"
        f"（≈108 次标量 GM 存/查询 ≈ 24 cycle/次 ⇒ ≈2.6k cycle/查询）。\n"
        f"- 为什么不是已闭方向：v649/v650 改的是 `RadiusGridScan` 的 `!bs` 回退路径（c4/c5 不走它），"
        f"本函数从未被任何炮碰过；`Duplicate` 只用常量 `-1`（v626 证过的形态），不碰 int32 算术/Gather/And"
        f"（11-24 三条真机 RE 已判死）。\n"
        f"- 预期：c4/c5 −20%~−40%（写回 2.6k -> ~0.1k cycle/查询），c6 同向小幅；µs 四格应零影响"
        f"（代码不在它们路径上）。\n"
        f"- 预登记判据：判题机 c4 **< 550 µs** 或 c5 **< 270 µs** 才算赢；任一 µs 格劣化 > 5% 视为税、要回滚。\n"
        f"- 未发（等判题读数）。\n",
        encoding="utf-8",
        newline="\n",
    )
    print(f"{name}: md5 {hashlib.md5(out).hexdigest().upper()} {len(out)} B ({len(out)-len(raw):+d})")


if __name__ == "__main__":
    main()
