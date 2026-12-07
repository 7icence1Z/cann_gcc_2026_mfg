# -*- coding: utf-8 -*-
"""给 build/cloud24_mk779.py 增加 `blocks` 模式：
尾部改成 `blockCount=rem/4, blockLen=32, srcStride=0(广播同一 32 B), dstStride=32(连续)`。

动机：`dma` 模式（单块、blockLen=rem*8）在真机上跑出 −41.7% 但 verify=FAIL；而同一份代码把
DMA 换回逐槽标量写就是 0 mismatch ⇒ 错在 `DataCopyPad` 落盘这一步。两个可疑点一次测掉：
① 单块长 `blockLen`（rem*8，最大 512 B）是否只按 32 B 粒度可靠；② GM 基址只 32 B 对齐够不够。
"""
import pathlib

p = pathlib.Path("build/cloud24_mk779.py")
t = p.read_text(encoding="utf-8", newline="")

BLOCKS = '''# `blocks` 模式：每 32 B 一块、块内连续、源重复读同一块（广播）。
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


def main():'''

OLD = "\ndef main():"
assert t.count(OLD) == 1
t = t.replace(OLD, "\n" + BLOCKS, 1)

OLD2 = '''    assert mode in ("dma", "scalar"), mode
    name = NEW if mode == "dma" else NEW + "-dbg"'''
NEW2 = '''    assert mode in ("dma", "scalar", "blocks"), mode
    name = {"dma": NEW, "scalar": NEW + "-dbg", "blocks": NEW + "-blk"}[mode]'''
assert t.count(OLD2) == 1
t = t.replace(OLD2, NEW2, 1)

OLD3 = '''    if mode == "scalar":
        assert text.count(DMA_BLOCK) == 1
        text = text.replace(DMA_BLOCK, SCALAR_BLOCK, 1)'''
NEW3 = '''    if mode != "dma":
        assert text.count(DMA_BLOCK) == 1
        text = text.replace(DMA_BLOCK, SCALAR_BLOCK if mode == "scalar" else BLOCKS_BLOCK, 1)'''
assert t.count(OLD3) == 1
t = t.replace(OLD3, NEW3, 1)

p.write_bytes(t.encode("utf-8"))
print("patched", len(t))
