# v862-qtile-qt1 —— 二分 `v861` 的 RE 归属（仪器炮）

## 血统
- 血统包：`ops/radius/v861-qtile`（145 085 B，md5 `A13CF1E26A1210D470CA149521D3D493`）⇒ 判题 **c4 Runtime Error**
- 本包：`145 369 B`，md5 `C301A498C5496F883D7318EF5EDFFF0B`，`CRLF=0`，`_suite_vec` **29/29**、`_suite_cells` **8/8** PASS
- **唯一变量**：`RadiusCellExact` 的入臂判据 `qt < 1` → **`qt < 2`** ⇒ **tile 臂整体不发动**，
  其余（`RadiusCellExactSerial` 的 ys 坐标缓存、`RadiusRowFlush` 整行/尾槽 DMA 落盘、tile 池布局）**与 v861 逐字节相同**。

## 判读表（一发定归属）
| 本包结果 | 结论 | 下一步 |
|---|---|---|
| **Pass**（c4 有数） | RE 在 **tile 臂**（满宽打包 / 切片 `GatherMask` / tile 池别名） | 修 tile 臂；同时本包本身就量到了「ys 缓存 + 整行落盘」的净收益 |
| **仍 c4 RE** | RE 在 **新落盘助手或 ys 坐标缓存**（`tDataCopyPad` 基址/长度、`trow0/1` 行缓冲越界、`ys` 别名） | 那 tile 臂根本没被怪罪，先修落盘段 |

## 为什么先做这一发而不是直接修
`v861` 一次动了三条臂（ys 缓存 / tile 打包 / 整行落盘），RE 只报"c4 Runtime Error"，无栈无行号。
盲修最可能是"改了三处、还错"⇒ 每次 10 min 间隔、每天 50 发，**用一发换确定的归属更省**。
本包同时有独立价值：即使 tile 臂全关，`ys` 缓存（v845 曾 c4 607.5）+ 整行落盘（`v860` 实测上限 14 µs）也应有正收益。

## 预期（`[UNVERIFIED]`）
c4 预期落在 **600~660 µs**（v845 的 607.5 与 v848 的 639.6 之间，取决于窗口）；`_suite_cells` 已证语义。
**反证条件**：若本包 c4 < 560 µs，说明「ys 缓存 + 整行落盘」本身就有 10%+ 的收益，tile 臂之外的账要重算。

## 边界
- 只新建本包目录；未改任何既有包 / `data/ tools/ docs/ refs/ handoff/ours/ .secret/ AGENTS.md`。
