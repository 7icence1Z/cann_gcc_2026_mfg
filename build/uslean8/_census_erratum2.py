# -*- coding: utf-8 -*-
"""在普查页页首补第二条勘误（幻影计数），指向终局账。"""
import io

p = 'build/uslean8/US4_VS_CENSUS.md'
s = io.open(p, encoding='utf-8', newline='').read()
anchor = "> 结论不依赖该档（四档 `get` 逐位相同），但该行应读作 `mid`。\n"
assert s.count(anchor) == 1
add = (">\n"
       "> ## 🔴 第二条勘误（2026-12-04，推翻本页 §3 的 `get` 口径）\n"
       "> 本页引用的 `get = 931 425` **不是真机上的标量读**：其中 **931 200（99.98 %）** 来自\n"
       "> `op_kernel/radius.cpp` **L1237-1261 的 `#if defined(FPGATE_LAND)`** 本地补丁 —— 为本地 g++ 门禁\n"
       "> 补的 `Cast(int64←int32)` / `Cast(int32←float)` / `MulAddDst` 三个**逐 lane** 实现，\n"
       "> **真机不定义该宏，一行都不编**。拆掉后 `get` 掉到 **225**（= 3 次/查询，取 y 三坐标）。\n"
       "> ⇒ 本页「薄臂多出 12 419 次/查询的逐 lane 标量读」（§3 末「改写目标的候选」）作废；\n"
       "> 「12 419 × 7.4 = 260 µs vs c1 7.024」那条不是「单价不适用」，而是**分子是幻影**。\n"
       "> 详细判决与算术恒等式见 [`US4_BODY_CLOSED.md`](US4_BODY_CLOSED.md) §2。\n"
       "> **本页另两条结论不受影响**：V→S 已每批一次（`SetFlag/WaitFlag` 计数，不经 `GetValue`）、\n"
       "> `segA=false` 死码（`bs`/`hit` 是自建计数器）。\n")
s = s.replace(anchor, anchor + add)
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
t = io.open(p, encoding='utf-8', newline='').read()
print('ok', len(t.encode()), 'CR', t.count('\r'),
      'ctrl', [hex(ord(c)) for c in t if ord(c) < 0x20 and c not in '\n\t'])
