# -*- coding: utf-8 -*-
"""补登 v861(RE) / v862(RE) / v863(WA) 三行 + FACTS §12.26（两条 32 B 硬规则）。"""
import pathlib

ROWS = [
    ["2026-11-25 09:19", "v861-qtile", "6b0637a885ad43bbe04c67b6",
     "9.037 / 7.420 / 71.854 / RE / SKIP / SKIP / SKIP / SKIP",
     "**c4 Runtime Error，c5-c8 Skipped**（query-tile + ys坐标缓存 + 整行落盘，+10 981 B）。**不是速度数据点**。"
     "c1-c3 Pass 不构成证据（其 armWorth 恒 false ⇒ 根本没进 cells 臂）。RE 归属由 v862 二分：关掉 tile 臂后**仍 RE**。",
     ""],
    ["2026-11-25 09:29", "v862-qtile-qt1", "6b063a0185ad43bbe05123b6",
     "8.687 / 6.870 / 69.255 / RE / SKIP / SKIP / SKIP / SKIP",
     "**二分炮**：v861 只把入臂判据 `qt<1` 改 `qt<2`（tile 臂整体不发动），其余逐字节不动 ⇒ **c4 仍 RE**。"
     "⇒ RE 不在 tile 几何，在 `RadiusRowFlush`：`DataCopyPad blockLen=(c1-b0)*8` 非 32 B 倍数（c4 命中数 1/3/7/21 ⇒ 8/24/56/168 B）。",
     ""],
    ["2026-11-25 09:39", "v863-qtile-fix32", "6b063c5885ad43bbe0560974",
     "8.767 / 6.873 / 70.221 / 680.677WA / SKIP / SKIP / SKIP / SKIP",
     "**两处 32 B 修复后 RE 消失**，但 c4 **Wrong Answer prec 0.999675** 且 680.677 µs（比 v848 慢 **6.4%**）⇒ tile 臂至今整体为负。"
     "两处修复均为真 bug 非旋钮：①掩码切片步长 `alf/8` 需 256 元素对齐（`~63` 只得 64 对齐，320/384/448 档步长 40/48/56 B）；"
     "②`DataCopyPad` 的 blockLen 需 32 B 倍数。WA 归属待 v864（tile 臂关 + 仅修②）二分。",
     ""],
]
p = pathlib.Path("build/shotlog.tsv")
t = p.read_text(encoding="utf-8")
while t.endswith("\n\n"):
    t = t[:-1]
assert t.endswith("\n")
for r in ROWS:
    assert len(r) == 6, r[1]
    assert r[2] not in t, r[2]
    t += "\t".join(r) + "\n"
p.write_text(t, encoding="utf-8", newline="")
print("rows", len(p.read_text(encoding="utf-8").strip().split("\n")) - 1)

ADD = """
### 12.26 ★★ 2026-11-25 09:42：**两条 32 B 硬规则（全仓首次实测）—— 长度也要对齐，不只是基址**

`v861-qtile`（c4 RE）⇒ `v862`（把 tile 臂整体关掉、其余逐字节不动）**c4 仍 RE**
⇒ 缺陷在**两条臂共用**的落盘助手。两处独立、**各自都足以让 c4 崩**；`v863` 同时修掉两处后 **RE 消失**（但见 §12.27 的 WA）。

#### 规则 1（新）：`DataCopyPad` 的 `blockLen` 也必须是 32 B 的整数倍

`RadiusRowFlush` 原式 `blockLen = (c1-b0)*8`，`head` 只对齐了**起点**。
c4（`k=64`）每 packet 新增命中数实测常为 **1 / 3 / 7 / 21** ⇒ 长度 **8 / 24 / 56 / 168 B**，**全部非 32 B 倍数** ⇒ `Runtime Error`。

> **为什么以前没炸**：本仓唯一外发先例 `v809`（`radius.cpp` L1608-1609）是 `(uint32_t)(kk*8)`，并带 `ok` 门（`k%8==0`）
> ⇒ `kk*8` **恒**为 32 B 倍数，**"非 32 B 倍数长度"从未被发过**。
> `AGENTS.md` §4 第 1 条只写了「**写粒度** 32 B / 行跨步 32 B / 基址对齐」，**没写长度**。

**⇒ 规则 1：`DataCopyPad` 的基址、`blockLen`、行跨步三者都要 32 B 对齐。长度不齐就把尾部 ≤3 个元素改标量写。**

#### 规则 2（新）：按查询切的**位图/掩码**切片长度必须是 256 元素（=32 B）的倍数

`RadiusCellExact` 的掩码切片 `u.tM()[(q-q0)*(alf/8)]`，而 `alf` 只由 `al=(used+63)&~63` 保证 **64 元素**对齐：

| `al` | 256 | 320 | 384 | 448 | 512 | 576 | 640 | 704 | 768 |
|---|---|---|---|---|---|---|---|---|---|
| `alf/8`（字节步长） | 32 ✓ | **40 ✗** | **48 ✗** | **56 ✗** | 64 ✓ | 72 ✗ | 80 ✗ | 88 ✗ | 96 ✓ |

⇒ 4 个 64 的倍数里只有 1 个（256 的倍数）安全。发作条件仅 `qt ≥ 2`（第 2 条查询起切片偏移非 0）。

**⇒ 规则 2：`~63` 这类 64 元素对齐只够"元素数对齐"，对**字节步长**不安全；凡以位图切片为输入的算子，切片必须 256 元素对齐。**

#### 方法论：RE 是**最便宜的二分器**
两个 RE 各花 1 发（10 min），换来"哪个臂坏了"的确定答案；盲修最容易一次改三处仍错。
**⇒ 从今往后：一个包同时动 ≥2 条新路径时，必须同夜连发一个"只关某一条臂"的二分包。**
"""
f = pathlib.Path("FACTS.md")
ft = f.read_text(encoding="utf-8")
assert "### 12.26" not in ft
if not ft.endswith("\n"):
    ft += "\n"
f.write_text(ft + ADD, encoding="utf-8", newline="\n")
print("FACTS", len(f.read_text(encoding="utf-8").encode("utf-8")))
