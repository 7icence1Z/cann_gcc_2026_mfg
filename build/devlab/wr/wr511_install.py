# -*- coding: utf-8 -*-
"""把 wr511 孪生落到 ops/radius/v532-probe-wr511（`_suite_vec.py` 只认 ops/radius/<pkg>），
并写 NOTES.md（**不含任何 24 位十六进制** ⇒ 不会污染台账；`tools/shots.py collect()` 靠它认炮）。"""
import hashlib
import io
import pathlib
import shutil

ROOT = pathlib.Path(".").resolve()
SRC = ROOT / "build" / "devlab" / "wr" / "_pkg511"
DST = ROOT / "ops" / "radius" / "v532-probe-wr511"
if DST.exists():
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
k = (DST / "op_kernel/radius.cpp").read_bytes()
h = (DST / "op_host/radius.cpp").read_bytes()

NOTES = u"""# v532-probe-wr511 —— **devlab 专用写端诊断孪生，永不上判题**

> **状态：未发 / 永不发。** 本包不是候选提交，是仪器：`diag != 0` 时输出是垃圾。
> 建它只为一件事 —— **量出写端在 `v511` 这个内核里的天花板**，然后才决定要不要为写端花判题额度。

## 血统与唯一变量

- 基底：`ops/radius/v511-f2cast`（今晚最好的一发，同刻复算均分 **24.395**）。
- 生成器：`build/devlab/wr/wr511_mk.py`（10 条 patch，每条断言 `count == 1`）。
- 内核 md5（生成时）：`KERNEL_MD5_PLACEHOLDER`
- host md5（生成时）：`HOST_MD5_PLACEHOLDER`
- 唯一变量：**新增第 4 个 attr `diag`（tiling 末尾追加 `uint32_t diag`）**，其余一字未改。

## 两个 bit

| bit | 含义 | 落点 |
|---|---|---|
| 0 | 跳过**命中写** `RadiusPut2` | 网格扫描 `if (!(a.ignSame && g == qbase + q))`；逐查询 `if (!(a.ignSame && jv == i))` |
| 1 | 跳过**空槽 `(-1,-1)` 填充** | 两个收尾循环的起点改成 `kk`（整段不执行） |

**`diag == 0` 时语义与 `v511` 逐位相同**：`(a.diag & 1u) == 0u` 恒真、空槽循环起点退回原值。
这一条由 `_suite_vec.py v532-probe-wr511` 离线验证（23 用例 × A 列标量链 / B 列向量臂逐字节相同）。

## 它要回答的问题（唯一的问题）

**在 `v511` 里，把写流量全部拿掉，c4/c5（以及其它格）会快多少个百分点？**

- 若 **< 3%** ⇒ 写端这条线**永久关闭**，不用再花一发判题额度，`WRITEEND_CLOSED.md` 的结论从"三连负"升级为"上限已量"。
- 若 **> 10%** ⇒ 写端值得一次真机 A/B 到发炮，第一发就按 `_suite_vec` + 真机 OUTBIN 逐字节的口径做。
- 若 **3~10%** ⇒ 记下来，除非同时拿到 cube 的读数，否则不单独开线。

## 纪律（三条，缺一条会变成假信号）

1. **同一二进制、同一形状、同一 UB 布局**做 A/B（`diag` 走 attr，不改 shape）⇒ 排除"两个包"的体积/布局差。
2. **median，≥10 轮 × 30 reps**，两种 bit 组合都要跑：`dmask=0`（基）、`dmask=1`、`dmask=2`、`dmask=3`。
   `1+2 ≠ 3` 的那种读数说明有耦合，要先解释再采信。
3. **`dmask=0` 的 OUTBIN 必须与 `v511` 真机 OUTBIN 逐字节相同**；不同 ⇒ 这份孪生没资格当仪器（先修再测）。

## 为什么不是"再攒一发"

`v384` 的教训：`_suite_vec` 29/29 PASS + 真机编译 `rc=0` 仍然台上 WA ⇒ **写端类改动的本地门禁不是充分条件**。
所以顺序必须是 **先量天花板（本包，零额度）→ 再决定要不要花额度**，而不是反过来。
"""
NOTES = NOTES.replace(u"KERNEL_MD5_PLACEHOLDER", hashlib.md5(k).hexdigest().upper())
NOTES = NOTES.replace(u"HOST_MD5_PLACEHOLDER", hashlib.md5(h).hexdigest().upper())
io.open(DST / "NOTES.md", "w", encoding="utf-8", newline="\n").write(NOTES)
print("wrote", DST)
print("kernel md5", hashlib.md5(k).hexdigest().upper())
