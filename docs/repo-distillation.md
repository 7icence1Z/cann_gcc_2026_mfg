# 仓库蒸馏建议（rev-compile 复核后固化，2026-11-16 17:50）

> 结论：**不要再写新文档**，最该蒸馏的是「证据 → 门禁脚本」这条链。
> 下面 10 条来自子智能体对本仓真机证据（`data/rank_*.json` 里 clang 原始报错）的回溯，
> 按“能否变成自动检查”排序。能变成检查的，才是该进仓库的东西；其余留在这里当备忘。

## A. 应做成 pack 前自动门禁（4 条，全部可脚本化）

| # | 检查 | 依据 | 当前值 |
|---|---|---|---|
| A1 | 上传目录只有 **4 个** 提交文件（`op_kernel/*_tiling.h`、`op_kernel/tiling_key_*.h`、`op_host/*.cpp`、`op_kernel/*.cpp`）+ 平台固定件 | 自造头文件不会被上传 ⇒ 编译期 `No such file or directory` | radius 变体目录 9 文件（含 NOTES/README/CMake）⇒ 门禁要白名单而不是计数 |
| A2 | 总字节数 **< 390 KB** | 上届：404 KB 编译超时 ⇒ 全 8 格 0 分 | radius ≈ 13 KB ✓ |
| A3 | `workspace_bytes` 严格 = 0 | 线上把 `aclrtMalloc` 计入耗时，实测 +920~1020 µs | radius 已是 0 ✓；**仅 AIV_ONLY 下安全**，换 MIX 必须非 0（eigh 已证框架不清 workspace） |
| A4 | 基线快照对账（模板 4 文件 + 只读件 md5） | 每改包先对账，避免“改了不该改的文件” | 待做：`data/baseline_md5.json` |

## B. API 可见性白名单（有真机证据才写）

| API | 不带 `using namespace AscendC;` 是否可见 | 证据 |
|---|---|---|
| `GetBlockIdx` | 能编过 | `data/rank_*.json` 平台日志 |
| `GetBlockNum` | **无先例** ⇒ 一律加 `using namespace AscendC;` | 本仓 radius v01 实测报 `undeclared identifier 'GetBlockNum'` |

## C. 「未验证构造清单」（上机前先小包试）

| 构造 | 状态 |
|---|---|
| `union` 做 float↔bits 位变换 | **本次已验**：v09 上机判题成功（WA，非编译错）⇒ 可用 ✓ |
| `#pragma clang fp contract(off)` | 未在真机验证过是否被接受；本次改用 `volatile` 绕过（v08 上机通过 ✓） |
| `volatile float` 强制 fp32 舍入 | v08 上机通过 ✓（耗时 +10 µs，慎用） |

## D. radius 契约的本地用例（不能用「8 格全过」代替）

首 K 按**扫描序**截断、未命中槽位 `(-1,-1)`、输出 **int64**、禁跨批配对、`r ≤ 0` 整段 `(-1,-1)`、
`ignore_same_index` 仅在**同一点集**时剔除、空 batch 的 ptr 相邻相等。
⇒ 每条都要有独立本地用例（含退化情形）。`tools/radius_hostsim.py` 目前只覆盖前 4 条，
且**参考实现仍是旧的批内窗口**（v07 之后 multi 用例的 FAIL 是预期行为，不是回归）。

## E. 32 B 落盘红线

当前输出是 **8 字节标量 GM 写**，不触发 32 B 粒度；一旦改成 `DataCopy`（`out + i*k*8` 不保证 32 B 对齐）
立刻触发 ⇒ 记成「改写即触发」，改之前先把行步长对齐到 32 B。
