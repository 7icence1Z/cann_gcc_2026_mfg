# -*- coding: utf-8 -*-
"""QUEUE §7.9.5：门禁对向量段语法无感（g1 踩到）+ v342 的真编译证据。"""
import io, sys
sys.stdout.reconfigure(encoding='utf-8')
P = r'D:\cann_gcc_2026_mfg\build\overnight\QUEUE_1120.md'
t = io.open(P, encoding='utf-8', newline='').read()
assert '\r' not in t
ADD = """
### 7.9.5 ⚠️ 门禁盲区（第 147 炮之后第二条硬事实）：`pre_submit` 对**向量段的语法**同样无感

g1 打 `NB` 补丁时把 `enum { NB = (DD==3)?3840:4864 };` 误写成 `enum { NB = 2048; };`（大括号里多一个分号），
结果 **`pre_submit.py` ⇒ `RESULT: PASS`（S1–S6 全绿）**，是 `denseH.py` 一编译才报 `error: expected declaration before '}'`。
根因还是那条：`#define RADIUS_HAVE_VEC 1` 在 `[CORE-BEGIN]` **之前** ⇒ hostsim 的 TU 里没有这个宏 ⇒
**整个向量段被预处理掉** ⇒ 门禁比的是"标量段的语义"，对向量段**连语法都不检查**。

⇒ **新增操作口径（与"签名逐字抄"同级）**：**凡改动落在向量段（`RADIUS_HAVE_VEC` 之后）的包，`pre_submit` PASS 之后必须再真编译一次向量段**，
否则那个 PASS 只是标量段的 PASS。本仓现成仪器两件：
- `python -B build/research/2dtile/denseH.py`（fp16 稠密/网格路的整文件 A/B，含语义对拍）；
- `python -B build/_syn342.py`（只编译不链接的语法体检，`gcc -c` + `shim2dt.h`，任意包可加进 `PKGS`）。

**第 148 炮已按此体检**：`v342-densenb2048` ⇒ `rc=0`，`SYNTAX OK`，TU 86184 B，core 59120 B（对照 `v332-gridtile-fp32` 同样 `rc=0`，TU 89734 B）。
"""
assert '### 7.9.5' not in t
t = t.rstrip('\n') + '\n' + ADD
assert '\r' not in t
assert not [c for c in t if ord(c) < 0x20 and c not in '\n\t']
open(P, 'wb').write(t.encode('utf-8'))
print('QUEUE_1120.md -> %d B' % len(t.encode('utf-8')))
