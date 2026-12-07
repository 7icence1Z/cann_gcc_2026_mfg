# -*- coding: utf-8 -*-
import io
P = "build/devlab/notes/PORTAL_STATE.md"
t = io.open(P, encoding="utf-8").read()
assert "### 4.15" not in t
SEC = """
### 4.15 2026-11-22 13:2x–13:5x：两条**订正**（一条 md5，一条把 +3.6 的账推翻）

**① 基线 md5 订正（我引用错了，传进了 v543/v544 的交办单）**
`ops/radius/v511-f2cast` 的内核 md5 是 **`578A5F72D1078AB46483E2DB7076E1DA`**（140 591 B / 2 252 行），
三处独立证据一致：v511 包内 NOTES、v513-armprobe NOTES:7、现算。
我此前一路引用的 `6F3411CD4322865051C8058DFD018831` **是 v541-segub 的旧产物值**（全仓仅出现在
`v541-segub/NOTES.md:11`）。凡是拿 `6F34…` 当"v511 血统"的地方都要改成 `578A5F72…`。

**② 🔴「L565/L751 造表 = 每核 4096 次 `SetValue` ≈ 20 µs ⇒ 砍掉 +3.6 均分」这条账推翻（预期增益 ≈ 0）**
- `L565`/`L751` 各是 **1024 次**（不是 4096），而且**两个 dtype 臂互斥**；
  4096 次那笔账属于 **`RadiusGridScan` 的造表 `L1119-1128`**（`ntab` + `ix64.SetValue(e>>1,…)` 成对写），
  **那里 `v520-tab2x` 已经改成 64 位成对写了**。
- 更硬的一条：`v513-armprobe`（已发炮）只关掉 fp32 侧两条**前置臂**就把读数打爆 ——
  c3 71.146→2 592 µs（**36.4×**）、c4 1 333→72 432（54.3×）、c5 928→55 831（60.1×）、c6 421→3 793（9.0×）、c1 18.5→50.5（2.72×）
  ⇒ **门控臂在判题格上根本不执行**（前置臂总是先短路）。而 `RadiusGridScan` 唯一静态门是 `ubEnd > 188 KB`，
  本算子 UB 峰值 ≈180 KB ⇒ 该门在这些形状上永远成功。
  ⇒ `L565`/`L751` 的造表段**不在任何判题格的热路径上**。

**⇒ `v544-cvidx` 判决：真机就算过，判题增益预期 ≈ 0 ⇒ 不发**（按现行判据"只发预期均分 > +0.5"）。
它的真实价值是**位置分离**：造表路线 4 次 RE 全在 `RadiusGridScan` 位置（`oIX` 只 64 B 对齐），
而本包在**门控臂位置**用的是 `v326-vecgate` 同位置/同函数/同表类型、真机 8/8 Pass 过的那两行
（`CreateVecIndex` + int32 `Muls`）⇒ 一旦真机 `rc=0` + OUTBIN 逐字节，就把「**API 可用、位置有罪**」钉成可复用结论。

**③ 顺带一条必须降级的数据：形状普查表的 dtype 位至少错一处。**
普查把 c3/c5 标成 `fp16=1`，但"纯 fp32 关臂补丁"让 c3 慢 36×、c5 慢 60× ⇒ 两者不可能同时为真
⇒ **普查表的 `fp16` 那一列不许再当已知量**（它直接决定走 `RadiusVecGateScan` 还是 `…Half`，必须重验）。

**④ 仪器边界（本轮最贵的一条，写死）**
本机 `_suite_vec` 29/29 + `_suite_seg` 8/8 逐字节**不能替代 bisheng 编译**：`v543-segvec` 三个门禁全绿、
判题仍判 **Compile Error**（sid `6b027c4d85ad43bbe0ecc98a`）。已知的两个"shim 看不见"的类别：
(a) **API 签名/重载是否存在**（本仓 `Cast` 只有 half↔float，**没有 float↔int32**；`GatherMask` 的 dst/src 必须同一 `T`）；
(b) **`DataCopyPad` 的尾部/块补齐语义**（shim 按紧密排列拷，真机把每个 `blockLen` 补齐到 32 B）。
⇒ **任何包在见过一次 bisheng `rc=0` 之前，都不许发。**
"""
io.open(P, "w", encoding="utf-8").write(t + SEC)
print("ok")
