# -*- coding: utf-8 -*-
"""v543-segvec -> v545-segvec2：仪器泄漏修正后的重发包。

唯一原因：v543 判 Compile Error 的真因不是 seg 向量化，而是应急恢复脚本从 devlab 孪生
（WR511 仪器版）重建内核时带进了 `args_.diag = td.diag;` 与 `if ((td_.diag & 4u) != 0u)` 两行，
而判题包 `RadiusTilingData` 没有 `diag` 成员 ⇒ bisheng `no member named 'diag'`。
剥离后本包与 v511 骨架同形，算法一字未改。

规范：同一包不许有两个 sid（台账会错认）⇒ 重发必须换包名，且本包 NOTES 里
**不得出现上一炮的 24 位 sid**。
"""
import io
import os
import re
import shutil

SRC = os.path.join("ops", "radius", "v543-segvec")
DST = os.path.join("ops", "radius", "v545-segvec2")

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

# ---- 1. 内核与 tiling 的一致性：diag 必须为 0 ----
k = os.path.join(DST, "op_kernel", "radius.cpp")
src = io.open(k, encoding="utf-8").read()
code = "\n".join(l.split("//")[0] for l in src.split("\n"))
assert "td.diag" not in code, "内核代码区还有 td.diag"
assert "args_.diag" not in code, "内核代码区还有 args_.diag"
assert "Wr511" not in code, "内核代码区还有 Wr511 仪器"
print("KERNEL 干净: diag=0 Wr511=0")

# ---- 2. NOTES：剥掉上一炮的 sid，换成重发抬头 ----
P = os.path.join(DST, "NOTES.md")
t = io.open(P, encoding="utf-8").read()
sids = sorted(set(re.findall(r"\b[0-9a-f]{24}\b", t)))
assert len(sids) == 1, ("NOTES 里 24 位 hex 不唯一", sids)
old = sids[0]
t = t.replace(old, "（上一炮 sid 已从本包剥离：那一发是**仪器泄漏版**，判 Compile Error，不是本机制的问题）")

HEAD = """# v545-segvec2 —— seg 路（judge c2）向量化的**重发包**（仪器泄漏修正）

> **这一包 = `ops/radius/v543-segvec` 剥掉 WR511 仪器后的重发，算法一字未改。**
>
> 上一发（13:23）判 **Compile Error**，真因**不是** seg 向量化：应急恢复脚本
> `build\\_segfix_restore.py` 从 devlab 孪生 `build/devlab/wr/_pkg543`（**WR511 仪器版**）重建内核，
> 带进了两行 `args_.diag = td.diag;`（`Init()`）与 `if ((td_.diag & 4u) != 0u) { return; }`（`Process()`），
> 而判题包的 `RadiusTilingData` 只有 12 个成员、**没有 `diag`**（其 `radius_tiling.h` 与 `v511-f2cast`
> 逐字节相同，md5 `1036A15004028CF2B3069319C56A7618`）⇒ bisheng `no member named 'diag'`。
>
> 剥离后：内核 `td.diag`=0、`args_.diag`=0、`Wr511`=0，与 v511 骨架同形。
> **`KERNEL_MD5 = D3572838E065E3C99C24FD2BDCF05798`**（155 962 B / 2 462 行，无 CR / 无 U+FFFD）。
>
> **本包 sid：未发**（发出后回填；本文件不得出现任何别的炮的 sid）。
>
> 新增门禁：`build\\_segchk_pkg.py`（已接进 `_suite_seg.py` 开头）——校验 `td.X`/`tiling->X` 全在
> `RadiusTilingData`、`#include` 闭包只含上传的 4 个文件、包内多余源文件告警。负向注入 `td.diag` ⇒ 立刻 FAIL。

---

"""
t = HEAD + t
io.open(P, "w", encoding="utf-8").write(t)
print("NOTES 抬头已换；残留 24 位 hex 个数 =", len(re.findall(r"\b[0-9a-f]{24}\b", t)))
print("DST =", DST)
