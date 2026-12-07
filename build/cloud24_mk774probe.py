# -*- coding: utf-8 -*-
"""v774-api32: 纯 API 真机探针（语义与 v735 逐字节相同），只为回答一件事：
   `Adds<int32>` 与 `Gather(int32 dst, int32 src, uint32 idx)` 这两条在 910B2 / CANN 9.0.0 上
   **能不能编译**（已知 RC=0 ✅）**能不能真跑**（这次要读数）。

为什么卡这两条：cells 臂（c4/c5）判题密度下 **56% 是标量写回**（≈128 次标量 GM 存/查询，
`2_roxy/qianyucloud/DECOMP_1124.md`），结构上「攒批」不可能——因为命中 id 只以 float 位存在 UB 里，
而 int64 的行要么逐命中标量写、要么必须整个一次 DMA。**整行一次 DMA 只差两件事**：
   ② `Adds<int32>`：把静态身份表 `[0..slab)` 加上 slab 基址 `st` ⇒ int32 的绝对点号表；
   ③ `Gather(int32,int32)`：把 `[id,0,id,0,…]` 交错排好（int64 的低位字 = id、高位字 = 0）⇒ 一次 `DataCopyPad`。
   `GatherMask(int32 dst, int32 src, …)` **本身就是已证的**（v735 L2049 就在用）。
本包把 ②③ 放在 `RadiusCellExact` 里**无条件执行**，跑完立刻重建 `u.hits`（同一条 `GatherMask`），
   ⇒ 输出与 v735 逐字节相同，contract 该 PASS 还是 PASS；**若 RE，就是这两条 API 真机不可用**，
  这条路当场关闭，不再浪费判题额度。
"""
import hashlib
import pathlib
import shutil

SRC = pathlib.Path("ops/radius/v735-qcells-ncby-n")
DST = pathlib.Path("2_roxy/cloud24_accel/v774-api32")

if DST.exists():
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

kp = DST / "op_kernel/radius.cpp"
raw = kp.read_bytes()
assert b"\r\n" not in raw
lines = raw.decode("utf-8").split("\n")

assert lines[2051 - 1].strip() == "PipeBarrier<PIPE_ALL>();", lines[2051 - 1]
assert "auto ids = u.hits.ReinterpretCast<float>();" in lines[2052 - 1]

BLOCK = """        PipeBarrier<PIPE_ALL>();
        // ===== [v774 · 纯 API 探针] 无条件执行 ⇒ 真机若 RE 就当场暴露；跑完重建 u.hits，语义逐字节不变 =====
        //   ② int32 的 Adds（给静态身份表加 slab 基址 st）；src 借已存在的 int32 视图，只为把指令跑出来
        Adds(u.hits, u.stride.ReinterpretCast<int32_t>(), (int32_t)1, (uint32_t)used);
        PipeBarrier<PIPE_V>();
        //   ③ int32×int32 的 Gather（把 [id,0,id,0,…] 交错排出来；idx 用已证的 stride 表）
        Gather(u.hits, u.hits, u.stride, 0u, (uint32_t)used);
        PipeBarrier<PIPE_V>();
        GatherMask(u.hits, u.packed(3).ReinterpretCast<int32_t>(), u.mask.ReinterpretCast<uint32_t>(),
                   true,(uint32_t)used,{1,1,0,0},nh);"""

lines[2050:2051] = BLOCK.split("\n")
out = "\n".join(lines)
assert "\r\n" not in out
kp.write_bytes(out.encode("utf-8"))
print("probe md5:", hashlib.md5(kp.read_bytes()).hexdigest().upper())
print("bytes    :", len(raw), "->", len(kp.read_bytes()))
