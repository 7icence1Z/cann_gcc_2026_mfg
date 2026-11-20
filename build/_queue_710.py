# -*- coding: utf-8 -*-
"""QUEUE §7.10：第 148 炮读数 + 块宽假设被否 + 新的二选一阶梯 + 第 150 炮预登记。"""
import io, sys
sys.stdout.reconfigure(encoding='utf-8')
P = r'D:\cann_gcc_2026_mfg\build\overnight\QUEUE_1120.md'
t = io.open(P, encoding='utf-8', newline='').read()
assert '\r' not in t
ADD = """
## §7.10 第 148 炮读数（`v342`，块宽 2048）⇒ **「块宽」假设被真机干净否掉**

### 7.10.1 读数原样

`v342-densenb2048`，sid **`6aff692885ad43bbe03a743d`**，`2026-11-20 05:24:56`，kernel md5 `1363AE39…` / 93329 B：

| 用例 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|
| 状态 | `Pass` | `Pass` | **`Runtime Error`** | `Skipped` | `Skipped` | `Skipped` | `Skipped` | `Skipped` |
| µs | 48.240 | 19.433 | — | — | — | — | — | — |
| prec | 1 | 1 | 0 | — | — | — | — | — |

判题原文（`cj.request('GET','/api/submissions/6aff692885ad43bbe03a743d')`，`.result[2].msg`）：
```
[Execution failed] returncode=2
[WARNING] The argument --export  is useless when --application is not empty
ACL error 507035
```
台账行：`3-7=RUNSSSS 8=S` ⇒ **与第 147 炮逐字同一种崩法**（同一格、同一个错误码）。
`shots_verify` ⇒ `OK 台账三要素: 148 / 148`。

### 7.10.2 ★ 被真机否掉的假设（不要再拿它排期）

第 147 炮的归因链是「`NB` 2048→4864/3840 ⇒ ① `Gather` 偏移 46068 B 越过已证上限 24564 B；② UB 164608 B」。
第 148 炮把 `NB` **退回 2048**（与 8/8 的 `v332` 逐位同宽度）：
**`Gather` 偏移上限 16376 / 24564 B、UB 74176 / 92480 B、`UNIT` 与两路索引表形态同包线** —— **仍崩在用例 3**。

⇒ **「块宽 / 偏移上限 / UB 峰值」三件事全部无罪**（至少在 2048 这一档；46068 B 那档仍未单独证伪，但已无排期价值）。
⇒ 第 147 炮 NOTES §1 与 AGENTS 里那条归因**降级为「未证实」**；`块宽纪律` 本身仍保留（它是"发前算资源"的纪律，不是归因结论）。

### 7.10.3 `v342` 与 8/8 的 `v332` 在网格臂内**只剩两处新代码**（这就是现在的全部嫌疑）

`v332`（第 140/144 炮 8/8）→ `v340`/`v342` 的全文件 diff 只落在 `RadiusGridScan`（用例 1/2 走标量臂 ⇒ 两发都 `Pass`，
且第 144→148 炮这两格读数 `46.247→48.240`、`17.203→19.433` 在仪器噪声内 ⇒ 与"网格臂之外的改动"一致）。
网格臂内相对 `v332` 的新代码只有：

| # | 新代码 | 执行时机 | 新 API |
|---|---|---|---|
| ① | **「探针 1」块**（`v342` **L1000–L1045**，46 行） | 进函数**无条件**跑一次 | `CreateVecIndex<int32>` / `Duplicate` / `CompareScalar(CMPMODE::GT)` / `GetValue` / **`GatherMask` ×2** |
| ② | **每查询的 `GatherMask` 压实**（`v342` L1175） | 每个点块 × 每条查询 | `GatherMask` / `GetValue` ×`K` |

**共同点是 `GatherMask`** —— 这也是本项目唯一一项"只在一次提交里跑过、且那一次不是网格臂"的 API。

### 7.10.4 ★★ 真机背书盘点（`GatherMask` 的**唯一**已验证形态）

全仓 `GatherMask(` 调用普查（`refs/**` + `ops/**`，剥注释）：

| 出处 | 调用 | 真机状态 |
|---|---|---|
| `ops/radius/v344-seggm-grid` L1373（第 145 炮 8/8） | `GatherMask(ix, ix, mk.ReinterpretCast<uint32_t>(), true, (uint32_t)len, {1,1,0,0}, selv)` | ✅ **8/8 跑过** |
| `ops/radius/v338-seggm` L955 | 同上形态 | ✅ 同源 |
| `refs/others/.../pinv_compact.h` L552、`pinv_dsl_common.h` L43 | `GatherMask(d, a, uint8_t(7), true, n, {1, (uint8_t)n, (uint16_t)(pitch/8), 0}, kept)` | 第三方参考，未在本仓真机跑 |
| `ops/radius/v336-norecheck` L820/836/949、`v340`/`v341` L1027/1040/1175、**`v342` L1029/1042/1175** | `GatherMask(sel, ixs, mk32, true, N, {1,1,0,0}, pc)` | ❌ **从未跑过**（147/148 都在之前就崩了） |

从"唯一跑过的那一版"里能读出的三条硬约束：

1. **`int32_t` 索引张量合法** —— `v344` 的 `LocalTensor<int32_t> ix`（L1428）就是它，8/8 过 ⇒ 排除"`int32` 不被 `GatherMask` 支持"。
2. **`dst` 与 `src` 是同一块**（`ix, ix`）—— 唯一验证过的压实是 **in-place**；`v342` 用 `sel`@`oTT` + `ixs`@`oIX` **两块不同缓冲**，这一形态**从未跑过**。
3. 唯一验证过的 mask 句柄写法是 **`mk.ReinterpretCast<uint32_t>()`**（同一对象转型），而 `v342` 用**另声明的** `LocalTensor<uint32_t> mk32(TPosition::VECCALC, oMK, LV_MK/4u)` 句柄。
   两者地址/长度等价，但"等价"没有真机背书。
4. 第三方参考把**第 2 个参数位（repeatTimes）设成与 mask 相等**（`{1, n, pitch/8, 0}`），而我们与 `v344` 都用 `{1,1,0,0}` —— 这条**只影响语义不影响崩溃**，留给"若 Pass 但 precision ≠ 1"的分支。

⇒ **当前主假设（H-GM）**：`GatherMask` 在"`dst ≠ src`"或"独立 `mk32` 句柄"形态下触发 vector core exception（507035）。

### 7.10.5 第 150 炮预登记 = `v350-noprobe1`（已武装 05:55:00，md5 `C23A613BB2097229B0902A940B2F5713`）

改动 = **只摘 ①（探针 1 整块，46 行 ⇒ 5 行注释 + `const uint32_t gLsb = 1u;`）**，② 逐字不动。
kernel **91402 B**、1533 行、crlf 0；UB 与 `v342` 逐位同（74176 / 92480 B）；门禁 `RESULT: PASS`（S6 同格 `wrap-attr-global-scan-beyondclamp`）；
**向量段真编译 `rc=0`**（`build/_syn342.py`，core 57347 B，TU 84408 B）。

| 读数 | 判据 | 下一步 |
|---|---|---|
| **c3 `Pass`，c4–c6 出读数** | ① 定罪（探针 1 里的 `GatherMask`/`CompareScalar` 组合） | **先算兑现档位**（`build/_expect148.py` 的 A/B/C/D 表：全额兑现均分 16.11→48.51）；不再碰 ① 类代码 |
| **c3 仍 `507035`** | ① 无辜 ⇒ **H-GM 落在 ②**（每查询压实） | 第 151 炮 = `v351`：把 ② 改成 `v344` 的 in-place 形态（`CreateVecIndex` 每查询重建 + `GatherMask(ixs, ixs, mk8.ReinterpretCast<uint32_t>(), true, nvu, {1,1,0,0}, selCnt)`）；**代价要预算**：每查询重建 2048 项 ≈ 32 条向量指令/块/查询，c4 的块查询数可能上万 ⇒ 先算再发 |
| c1/c2 明显变差（>2×） | 摘块不该影响标量臂 | 说明摘块动了别的东西 ⇒ 停下核对 diff |
| `TLE` | 稠密扫跑通但极慢 | 转调 `GRID_QMAX` 轮数，不许再动块宽 |

**若 ② 也不能用 `GatherMask`**（`v351` 仍崩），备选是"标量按位扫 `mk8`"（`nvu/32` 次 `GetValue` + 位测试），
它是纯标量、无新 API 风险，但每组块查询要有 ~64 次标量读 —— 先在 `build/_expect148.py` 式成本模型里算清再决定。

### 7.10.6 顺带钉死的两条

- **`AGENTS.md` 的"147 炮归因"必须改写**（块宽无罪）；`块宽纪律` 保留但改成"发前算资源"，不再挂在这条归因上。
- **`v348`（g1 的 fp16 稠密包）不宜在网格臂未通之前发**：它与 `v342` 共用同一套 `GatherMask` 形态，
  崩因未明前发射只会在用例 3 得到同样的 507035（且它靶的是 c7，本来就要等 c3–c6 通）。
"""
assert '## §7.10' not in t
t = t.rstrip('\n') + '\n' + ADD
assert '\r' not in t
assert not [c for c in t if ord(c) < 0x20 and c not in '\n\t']
open(P, 'wb').write(t.encode('utf-8'))
print('QUEUE_1120.md -> %d B' % len(t.encode('utf-8')))
