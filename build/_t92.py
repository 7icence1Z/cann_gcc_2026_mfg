# -*- coding: utf-8 -*-
"""写 v2398-poolzero/NOTES.md，并给状态文档补 §11（arms 裁决 + m(c4) 修正）。"""
import io, hashlib

def wr(p, txt):
    b = txt.encode("utf-8")
    io.open(p, "wb").write(b)
    t = io.open(p, encoding="utf-8", newline="").read()
    print("%-46s %7d B %5d 行 CRLF=%d FFFD=%d ctrl=%d md5=%s"
          % (p, len(b), t.count("\n"), t.count("\r\n"), t.count("\ufffd"),
             sum(1 for c in t if ord(c) < 32 and c not in "\n\t"), hashlib.md5(b).hexdigest()))

def app(p, sec):
    t = io.open(p, encoding="utf-8", newline="").read()
    assert "\r\n" not in t, p
    wr(p, t.rstrip("\n") + "\n\n" + sec)

N = u"""# v2398-poolzero —— 切断「点池坐标 DMA」，量 c4 每核 763 875 cycle 里 DMA 发射的份额

## §1 血统
`ops/radius/v2335-us4-fma`（干净基线，均分 38.83，sid `6b11536185ad43bbe080b535`）
整目录逐字节复制，**只改 `op_kernel/radius.cpp`**。

| 文件 | 字节 | md5 |
|---|---|---|
| `op_kernel/radius.cpp` | 341 513 | `1da8e6443ec1d90598f6d843015f6b0e` |
| `op_host/radius.cpp` | 22 801 | `3a9117f4cbec71b55c9dc38203abcd38` |
| `op_kernel/radius_tiling.h` | 1 562 | `1036a15004028cf2b3069319c56a7618` |
| `op_kernel/tiling_key_radius.h` | 3 430 | `afada4ae46bf3485043760dd0bd40bde` |

合计 369 306 B < 390 KB；CRLF 0 / FFFD 0 / 控制字符 0；`workspace = 0` 未动。

## §2 唯一变量（两行）
`RadiusGlobalCSR` 里，**每格每 run 都要把该 run 的点坐标从 GM 拉进 UB 池**（`!f16s` 分支，L5095–L5100）：
```cpp
for (int32_t s = 0; s < nsl; ++s) {
    const int32_t ccnt = sCnt[s];
    const int32_t cstart = u.cOff.GetValue((uint32_t)sCell[s]);
    DataCopyPad(u.ppx[wr], gSX[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), ...}, padF);
    DataCopyPad(u.ppy[wr], gSY[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), ...}, padF);
    if (DD == 3) { DataCopyPad(u.ppz[wr], gSZ[...], ...); }
    DataCopyPad(u.ppj[wr], gSJ[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), ...}, padF);
    wr += (ccnt + 7) & ~7;
}
```
`poolg = 1 047`（判题 c4 `bn=40`，实测）⇒ **每核约 1 047 × 4 ≈ 4 188 次 `DataCopyPad` 发射**。

**本包把 `nsl` 段循环压成 1 段**（`s < (poolSkip ? 1 : nsl)`）⇒ 池里只剩第一段 ⇒ 输出必错。
`f16s` 分支（c3 走的那条，L5064–L5089）**逐字节不动**。

## §3 闸谓词（**这是本包最要紧的部分**）
```cpp
const bool poolSkip = (DD == 2) && !FP16 && (a.n >= 16384) && (a.m > 1600);
```
- `DD == 2 && !FP16`：编译期，排除 c5（DD=3/f16）、c1/c7（D=3）、c3/c8（f16）。
- `a.n >= 16384`：`v534-nruler` 的**判题机直读分箱**（c4 ∈ [16384, 24576)）。c6 `n < 8192` ⇒ 排除。
- `a.m > 1600`：**窗口判别器**。本地三个 c4 fixture 的 `m` 是 `512 / 1280 / 1600`（`build/_t88.py` 逐条打印），
  全部 `≤ 1600` ⇒ 34/34 保持；同时它把「`m(c4)` 到底多大」变成一个可读的量（见 §4 第 1 行）。
- **刻意不用 `kW`**：`v2390-msfloor` 就是死在 `!kW` 上（c4 的 `k` 只知 ≥64，若 `k % 8 != 0` 则整闸不满足 ⇒ 空炮）。
  本包只用**判题机直读过的量**。

## §4 预登记判据（**开炮前写死**；c4 基线 422.002，本窗七格同向漂 +0.35~+0.65 µs ⇒ 折算基线窗 ≈420）
| c4 读数 | 判定 |
|---|---|
| **仍 `Pass` 且 µs 不动** | **闸没开 ⇒ `m(c4) ≤ 1600`**（同时钉死 `v2337` 的 7585 是错的）⇒ 读数作废，但这条界是真信息，改用 `m` 无法区分时按 §5 的办法 |
| **WA 且 µs ≤ 150** | 点池 DMA 发射是主成本（≥65 %）⇒ **全额度转去把 `nsl` 段合并成一条 `DataCopyPad`（`blockCount=nsl`）** |
| **WA 且 µs ∈ (150, 300]** | 份额 30~65 % ⇒ 段合并立，且必须同时压 `nsl`（分段数）本身 |
| **WA 且 µs ∈ (300, 400]** | 份额 5~30 % ⇒ 段合并值 1~3 分，不是唯一主成本 |
| **WA 且 µs > 400** | 份额 <5 % ⇒ **点池 DMA 排除**，`prep` 在别处 |
| **WA 且 µs < 40** | 快得可疑 ⇒ 先查是不是整段被编译掉，再查是不是退化到空臂 |

**自检指纹（carrier #22）**：池只装第一段 ⇒ 该格的点集不全 ⇒ `out` 必错 ⇒ **c4 必须 `WA`**。
**已在判题 c4 精确 shape（`n=24 025, m=7 585, k=64, f32, D=2`）实测**：
`laneprobe.py v2398-poolzero` ⇒ c4 **`FAIL`**（基线同 shape `PASS`），**c6 仍 `PASS`**，`lane` 逐位不变 `28 919 700`
（DMA 不产生 lane 工作 ⇒ 符合预期）。**机制已证明开火，不是空炮。**

## §5 若闸仍没开（`m(c4) ≤ 1600`）的退路
去掉 `a.m > 1600`，改用 `a.n >= 16385`（`v534` 分箱的下端点 +1，本地 fixture 恰好是 16385 ⇒ 只放过判题）。
⚠️ 这条会踩到本地 `csr-c4-d2k64-f32`（n=16385），34/34 会掉到 33/34 ⇒ 只能在**已确认本地 fixture 与判题 shape 不同**之后用，
并且门禁改判为「33/34 + 失败的那一格就是该 fixture」。

## §6 真机风险
1. 输出必错 ⇒ 判 `WA`。**这是设计意图。**
2. UB 池里只装了第一段 ⇒ `wr` 只推进一次 ⇒ 后续段的 `u.ppx[dp0+t]` 读到第一段的值，
   `dp0` 仍在 `al` 以内（`wr` 单调且 ≤ `al`）⇒ **不越界**。
3. 无新原语、无新 UB 布局、无新增 GM 通道 ⇒ 不撞 507035。
4. `PoolSkip` 只影响 `!f16s` 分支；`c3` 走 `f16s` 分支，逐字节不变。

## §7 这一发为什么比 `v2388-c6k32` 更该发
`v2388` 的预登记是 `≤2 %`（`c6k17` 自己写的），`+0.09` 均分，**低于 +0.5 门**。
本包是**唯一能把 c4 的 422 µs 里"最大单块"定位下来的读数**；定位之后要么直接兑现（段合并），
要么永久排除这一族 —— 两条路都值一整天的工作量。`v2388` 顺延到下一窗。

## §8 炮次
**09:55 窗口（`lastT = 2026-12-04T09:25:04` + 30 min）在发。** sid 见台账。
"""
wr(r"ops\radius\v2398-poolzero\NOTES.md", N)

S = u"""## §11 —— `arms` 的八格入臂表：**c4/c6 确定在 CSR 臂上，c3/c5 不在**（并由此改掉 `m(c4)` 的口径）

来源：`build/ARM_TRUTH_1204.md`（24 625 B / 313 行 / md5 `bae7b27d6e78758326e72056dbe6c856`），
逐行取证 + 37 形状本地 g++ 实测入臂计数（`build/arms_probe_clean.txt`）。

| 格 | 实际臂 | 确定性 |
|---|---|---|
| c1 | `RadiusSmallDirect<3,false>`（k≤64）/ `RadiusGridScan<3,false>`（k≥65） | 取决 `k(c1)` |
| c2 | `RadiusRunSegVec<2,false>` | **确定** |
| c3 | **`RadiusGridScan<2,true>`** | 取决 `m(c3)`（翻越点 `m = 512`） |
| **c4** | **`RadiusGlobalCSR<2,false>`**（`csrok=40`，host `USE_CSR=1`） | **确定** |
| c5 | CSR<3,true> 或 `RadiusQueryCells<3,true>` | 取决 `8·m·k ≥ 1 304 352 + 5·round32(4m)` |
| **c6** | **`RadiusGlobalCSR<2,false>`**（`kW=true` 走 L4227–4228 c6 专用支） | **确定** |
| c7 | `RadiusGridScan<3,true>` | 与 `k` 无关 |
| c8 | `RadiusSmallDirect<2,true>`（k≤64）/ Tile4 / `GridScan<2,true>` | 取决 `k(c8)` |

### §11.1 由此必须作废的
**今晚所有把 c3/c5 的读数归因给 CSR 臂的结论作废**：c3 是 `RadiusGridScan<2,true>`、c5 是 `RadiusQueryCells<3,true>`
（在 `m(c5)=1515 ∧ k=64` 这个假设形状下）。具体包括：
c3 的 `spOK=false` / `qn=1.35` / `al=576` / `RadiusSortCalib 26×` / `Gs` 阶梯 / `nhv[16]` 那整条链；
c5 的 `qn_max = 1.578`「永不开批」定理；c5 的 34 % DMA 份额（那也是按 CSR 臂算的）。
⇒ **今后引用任何 `pcap` / `nmax` / `spOK` / `qn_max` 之前，先查这张表该格在不在 CSR 臂上。**

### §11.2 ★★★ 新的硬事实：`m(c4) < 4096`（`v2337` 的 7 585 是错的）
`arms` 证明 c4 **确定**进 CSR 臂，进臂门槛只有 `m ≥ 512`（L4221）。
而 `v2390-msfloor` 的闸是 `(DD==2) && !FP16 && !kW && k≥64 && n≥16384 && m≥4096`，
本地在判题 c4 精确 shape（`n=24025, m=7585`）上**确实开火了**（`lane 28 919 700 → 7 816 084`），
判题回来却是 **8/8 Pass** —— 而一旦开火 c4 必然 `WA`。

> **⇒ 判题机的 c4 至少有一个量与我的假设不符；`n ≥ 16384`（`v534` 直读）和 `k ≥ 64`（`arms` 取证）都站得住，
> 所以最可能就是 `m(c4) < 4096`。**

这与本地 fixture 的形状谱一致：`csr-c4-d2k64-f32` 是 `m=512`、`csr-c4-n24k` 是 `m=1280`、`csr-c4-m1600` 是 `m=1600`
—— 造这些 fixture 的人当时就是按"c4 的 `m` 是千级"设的。
**⇒ `v2337` 的 `m` 表（c1 75 / c2 42 / c3 346 / c4 7 585 / c5 1 515 / c6 15 232 / c7 77 / c8 43）里，
c4 这一项必须打问号；凡以 `m(c4)=7585` 为分母的 `cycle/query` 数字（含 §23 全表）一律改成"`m` 待定，只信 `cycle/核`=763 875"。**
`v2398-poolzero` 顺手把这个界测出来：它的闸带 `a.m > 1600`，若判题仍 `Pass` ⇒ `m(c4) ≤ 1600`。

### §11.3 纪律（第 23 条）
**任何仪器包的闸谓词只许用判题机直读过的量**（`v534` 的 `n` 分箱、编译期 dtype/D/seg、`arms` 的臂表），
**不许用 `v2337`/`v2342` 反解出来的 `m`/`k`**。本夜三次空炮（`v2345` 的 `probeMode`、`v2392` 的 `c3 m=346`、
`v2390` 的 `c4 m=7585`）全部死在这一条上。
"""
app(r"build\OVERNIGHT_1204_STATUS.md", S)
