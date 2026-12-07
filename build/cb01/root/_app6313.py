# -*- coding: utf-8 -*-
"""Append §63.13 to FACTS.md: retract TABLE_CLOSED §1's plane price."""
import io, hashlib, re

P = 'FACTS.md'
txt = io.open(P, encoding='utf-8', newline='').read()
n0 = len(txt.encode('utf-8'))
assert n0 > 460000, n0
assert '\r' not in txt
assert '## §63.13' not in txt
assert '## §63' in txt

NEW = '''
### §63.13 🔴 撤回 `TABLE_CLOSED.md` §1 的「免表经济账」—— 它把 fail-safe 的读数当成了 pad 的读数

**这一条比 §63.2 更要紧**：§63.2 关掉的是一个机制；这一条关掉的是一张**被标成「经济账（可永久引用）」的错表**。
它的危害已经在 2026-11-26 早上复现了一次 —— 一个**完全独立、没读过任何人产出**的 agent（`redund`，
被派去做「strided pad vs `Gather` 的盈亏平衡」）从台账里读到这张表，得出
「你派单里那个未知数 `c` 不是未知的；合法性/语义风险已解除」，并据此建议**直接判负**。
**方向恰好对了，理由全错。** 理由错了，下一个想从别的角度复活这条路的人就还会被它误导。

#### （1）台账原文（`build/devlab/notes/TABLE_CLOSED.md` L14–L31，逐字）

> ## 1. 方向 A：免表（用 `NRC_GM_PLANE=1` 的 4 B 块 DMA 跨步拆平面替代 `Gather`）
> **结论：技术上可行、逐字节正确，但慢 2~3 倍。永久关闭。**
>
> `detable` 2026-11-20 16:32 真机实测（`v380-notab`，`NRC_GM_PLANE 0→1`，全仓第一次让这一支过真机编译器）：
> | 编译 / 安装 | `BUILD_RC=0` / `INSTALL_RC=0` |
> | OUTBIN vs `v373` | `D=3 n=1024` 同 `4128ee64`、`D=3 n=16385` 同 `0d9c7f06`、`D=2 n=16385` 同 `d42bb85f`（每档 5 轮） |
> | **`n=1024 D=3`** | A **30.36** → B **105.94 µs**（**0.29×**） |
> | **`n=16385 D=3`** | A 39.9 → B **97.3 µs**（**0.41×**） |
> | **`n=16385 D=2`** | A 39.7 → B **49.3 µs**（**0.81×**） |
>
> **经济账（可永久引用）**：4 B 块的跨步 `DataCopyPad` ≈ **5~11 ns/点/平面**；
> `ix` 表 ≈ **5 ns/项，且一次建表管 `DD` 个平面**
> ⇒ **`DD=3` 时免表贵 3 倍、`DD=2` 贵 2 倍。**
> ⇒ **造表不可能被「少搬一次」打败，只能被「更便宜的写表」打败。**

#### （2）`v380-notab` 自带语义自检，而它必然失败

`ops/radius/v380-notab/op_kernel/radius.cpp` **L1024–1049 逐字**（我亲自读的原文，不是转引）：

```
1024|     // ---- 探针 2（仅 plane 模式）：strided DataCopyPad（blockLen = 4 B）的语义自检 ----
1025|     //   A 路唯一的语义风险就是"blockLen = 4、srcStride = (DD-1)*4"到底按不按预期搬。
1026|     //   拿前 8 个点与 GM 真值逐元素比；不一致 ⇒ **当场交回老路**（NOTES §7 的 RE 归因链）。
1027| #if NRC_GM_PLANE
1028|     if (n >= 8) {
1029|         DataCopyExtParams cpp;
1030|         cpp.blockCount = (uint16_t)8u; cpp.blockLen = 4u;
1031|         cpp.srcStride = (uint32_t)((DD - 1) * 4); cpp.dstStride = 0u; cpp.rsv = 0u;
1032|         DataCopyPadExtParams<float> ppp;
1033|         ppp.isPad = false; ppp.leftPadding = 0u; ppp.rightPadding = 0u; ppp.paddingValue = 0.0f;
1034|         DataCopyPad(c0, gx[0], cpp, ppp);
1035|         DataCopyPad(c1, gx[1], cpp, ppp);
1036|         if (DD == 3) { DataCopyPad(c2, gx[2], cpp, ppp); }
1037|         SetFlag<HardEvent::MTE2_V>(0);
1038|         WaitFlag<HardEvent::MTE2_V>(0);
1039|         bool ok = true;
1040|         for (uint32_t e = 0; e < 8u; ++e) {
1041|             if (c0.GetValue(e) != xgp[e * (uint32_t)DD + 0u]) { ok = false; }
1042|             if (c1.GetValue(e) != xgp[e * (uint32_t)DD + 1u]) { ok = false; }
1043|             if (DD == 3) {
1044|                 if (c2.GetValue(e) != xgp[e * (uint32_t)DD + 2u]) { ok = false; }
1045|             }
1046|         }
1047|         if (!ok) { return false; }
1048|     }
1049| #endif
```

按 §63.2 的 `Normal` 语义，`c0.GetValue(e)` 在 `e ≥ 1` 时读到的是**块 0 的 32 B 区**里的 dummy（= 该块首元素 `xgp[0]`），
而比的是 `xgp[e*DD]` ⇒ **`e ≥ 1` 全部不等** ⇒ `ok = false` ⇒ **`return false`** ⇒
**整个 `RadiusGridScan` 交回老路（标量链）**。

⇒ **三条真机读数全部是"回退后的时间"，`OUTBIN` 逐字节相同恰恰就是这个回退成功的签名。**
`105.94 / 97.3 / 49.3 µs` **一次都没有量到 pad 本身。**

**`v380-notab` 的 `n` 是 `1024 / 16385 / 16385`，全部 `≥ 8` ⇒ 三档无一例外都触发了自检。**

#### （3）旁证：`v336-norecheck` 的存在本身就说明自检一直在拦

同一次扫描（`ops/radius/*/op_kernel/radius.cpp`）：

| 包 | `NRC_GM_PLANE` | 探针 2（`GetValue(e)`）命中 | 真机读数 |
|---|---|---|---|
| `v373-ntab` | **0**（老路，对照组） | 3 处（L1032–1035） | 有 |
| **`v380-notab`** | **1** | **3 处（L1041–1044）** | 有（B 更慢） |
| **`v336-norecheck`** | **1** | **0 处** | **从未发过** |

⇒ `v336-norecheck` 的包名直译就是「去掉复查」。它被造出来，唯一的用途就是**绕过那道一直在 `return false` 的自检**。
**它没发过。** 也就是说：**这条路唯一一次"绕过自检"的机会，从来没被用掉。**

#### （4）撤回清单

| 原文 | 判决 |
|---|---|
| 「技术上可行、**逐字节正确**」 | 🔴 **作废**。逐字节相同 = fail-safe 生效，不是正确性证据。按 §63.2 语义**不正确**。 |
| 「4 B 块的跨步 `DataCopyPad` ≈ **5~11 ns/点/平面**」 | 🔴 **作废**。该数由"回退后的总耗时 − 基线耗时"除以点数得出，**分子不是 pad 的时间**。 |
| 「`DD=3` 时免表贵 3 倍、`DD=2` 贵 2 倍」 | 🔴 **作废**（同一误归因）。 |
| 「经济账（**可永久引用**）」 | 🔴 **撤销这个标签**。它被标成永久可引用，六天后就骗倒了一个新 agent。 |
| 「造表不可能被『少搬一次』打败，只能被『更便宜的写表』打败」 | 🟡 **结论可能仍真，但不再是这张表的推论**；要用必须重新找证据。 |
| 「方向 A 永久关闭」 | 🟢 **维持**，但理由换成 §63.2（**语义不成立**），不是"太慢"。 |

#### （5）新纪律（第 9 条盲点，与前 8 条都不同）

> **「与基线逐字节相同」在一个自带 fail-safe 的包里，不是正确性证据，而是 fail-safe 生效的证据。**

一条 A/B 读数只有在**机制被证明真跑过**之后，才对机制说话。判别手段：
1. **读 A 臂源码里有没有 `return false` / 自检 / 回退**，且它的触发条件在这组输入下是否必然成立；
2. **问「如果机制跑了，输出会是什么」**——若"机制跑了"与"输出相同"**不可能同时成立**，那输出相同就证明机制没跑；
3. 与 `AGENTS §9 ⑳` 是同一条法则的两种形态：**⑳ 是"本地门禁全绿 = 旧路自比旧路"，这里是"真机 A/B 逐字节相同 = 回退自比回退"**。

**并且：一条被判死的路，如果它的"死因"写错了，它会以错误的理由继续杀死未来的方案。**
「慢 3 倍」会让人想"那就把 pad 优化三倍"；「语义错」才让人明白该换形态。
⇒ **判死一条路时，死因必须和判决本身一样严谨。**

#### （6）对 `redund` 的 §4 交付的处置

它的**算术是对的、独立可重跑**（`build/cb01/redund/plane_be.py`），我保留三条结论：
1. **`c4` 单格天花板只有 `+0.446 < +0.5` 发炮门** ⇒ 哪怕 pad 完全免费，c4 也不该为这条机制单独发炮。**这是它给的新界，我采纳。**
2. **`c5` 的上限 `+3.794`；净零平衡点 `c ≤ 1.512 cycle/块`（连交织 `DataCopy` 一起记）/ `1.833`（只记 `Gather`）。**
3. **UB：`raw [106 496,131 072) ⊂ dist [106 496,122 880) ∪ term [122 880,139 264)`；`halves [131 072,143 360) ⊂ term ∪ work`**
   ⇒ **"释放装填缓冲"腾出的是 `0 B`，不是 `24 576 B`。**（`§63.11` 第 1 行据此再降一级：`NB → 4096` 连"腾 24 576"这个前提都没有。）
4. **`slab + packet ≤ 4 736` 是硬上界 ⇒ `slab` 最大 `2 688`、`packet` 最大 `2 688`**（要动要整体上移 4×增量，属另一族）。

**不接受的一条**：它建议「`c` 不是未知数，直接判负」。**`c` 仍然未知**，因为那个价从来没被量到（§63.13-(4)）。
**但它"倾向直接判负"的动作是对的** —— 理由换成 §63.2。
'''

out = txt + NEW
assert out.encode('utf-8').count(b'\r\n') == 0
io.open(P, 'w', encoding='utf-8', newline='\n').write(out)
chk = io.open(P, encoding='utf-8', newline='').read()
n1 = len(chk.encode('utf-8'))
print('FACTS %d -> %d B (%+d) lines %d -> %d' % (n0, n1, n1 - n0, txt.count('\n'), chk.count('\n')))
print('md5', hashlib.md5(chk.encode('utf-8')).hexdigest().upper())
print('CRLF', chk.encode('utf-8').count(b'\r\n'), 'ctrl', len([c for c in chk if ord(c) < 0x20 and c not in '\n\t']))
