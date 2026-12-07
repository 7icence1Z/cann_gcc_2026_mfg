# -*- coding: utf-8 -*-
"""给 build/cloud24_mk779.py 增加 `rmw` 模式（读回-改-写整行，最终候选）。

为什么改成整行：
  `dma` 模式（单块 `blockLen=rem*8`、GM 基址只 32 B 对齐）真机 −41.7% 但 verify FAIL 0.6%；
  把同一份代码的 DMA 换成逐槽标量写即 0 mismatch ⇒ 错在 `DataCopyPad` 落盘：
  要么它按 512 B 单位落盘（尾段写会溢出到下一行行首，而下一行的命中已经写好了），
  要么 32 B 对齐的基址不够。整行（`a.k*8 == 512 B`，行基址 `i*512` 恒 512 B 对齐、
  长度恰一个 512 B 单位）对两种情况都免疫。

每查询 4 次 DMA（读 o0/o1 整行 → UB 里把 `[cnt,k)` 刷 -1 → 写回整行），
仍远少于 108 次标量 GM 存；`[cnt, st)` 那 0~3 槽用 UB `SetValue` 补（不动命中）。
"""
import pathlib

p = pathlib.Path("build/cloud24_mk779.py")
t = p.read_text(encoding="utf-8", newline="")

RMW = '''RMW_BLOCK = """    // ===== [v779 · 本包唯一变量] 尾部空槽：逐槽标量 GM 存 -> 整行「读回-改-写」 =====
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


def main():'''

OLD = "\ndef main():"
assert t.count(OLD) == 1
t = t.replace(OLD, "\n" + RMW, 1)

OLD2 = '''    assert mode in ("dma", "scalar", "blocks"), mode
    name = {"dma": NEW, "scalar": NEW + "-dbg", "blocks": NEW + "-blk"}[mode]'''
NEW2 = '''    assert mode in ("dma", "scalar", "blocks", "rmw"), mode
    name = {"dma": NEW, "scalar": NEW + "-dbg", "blocks": NEW + "-blk", "rmw": NEW + "-rmw"}[mode]'''
assert t.count(OLD2) == 1
t = t.replace(OLD2, NEW2, 1)

OLD3 = '        text = text.replace(DMA_BLOCK, SCALAR_BLOCK if mode == "scalar" else BLOCKS_BLOCK, 1)'
NEW3 = ('        text = text.replace(DMA_BLOCK, {"scalar": SCALAR_BLOCK, "blocks": BLOCKS_BLOCK,\n'
        '                                         "rmw": RMW_BLOCK}[mode], 1)')
assert t.count(OLD3) == 1
t = t.replace(OLD3, NEW3, 1)

p.write_bytes(t.encode("utf-8"))
print("patched", len(t))
