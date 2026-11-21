# IMPL_NOTES —— `v500-smallcell` 落地报告：**PATCH §1 与源码结构性分歧，不可落地**

> 作者 `v500-impl`（实现子代理，**无 NPU、无判题额度**）。未上机、未发炮、未改任何既有包。
> 上游：`PATCH_v500.md`（规格）、`REPORT.md`（机制与预算）。
> 产物：`ops/radius/v500-smallcell/`（血统 `v468-mixaiv`，内核 md5 `473BE1DA…` → `667BCB5A…`）。
> 本文件是本次**唯一的判断依据**：先看 §1 结论，再看 §3 的算术指纹。

## 1. 结论（三句话）

1. **改点 B（装载段按 `T` 分块）是对的**：单独落地 ⇒ `_suite_vec` **29/29 PASS**。
2. **改点 A（`ntab = min(n, T)`）是错的**：与改点 B 一起落地 ⇒ **16/29 FAIL**，且失败是**确定性**的。
3. 错因不是尾块对齐、不是 `vc < T`、不是 `D=3 的 base 8`，而是 **PATCH §0 漏算了表的第二个消费者**：
   `GatherMask(sel, ix, …, calCount = nvu, …)`（扫描段 L1273 血统行号）按**整块 `valid`（≤ `NB` = 512/2048）**
   读 `ix`，而 `Gather` 只需要 `[0, T)`。**只要扫描段不许动，表就必须造满 `min(n, NB)` 项 ⇒ `T` 一分钱也省不到。**

## 2. 规格 vs 源码：逐条对账

| PATCH 的说法 | 源码事实 | 判定 |
|---|---|---|
| §1 L20–23：`ntab = min(n, T)`，「`Gather` 的 `e` 定义域缩到 `[0,256)`，由 `dst` 偏移承接」 | ✔ 对读点 ①（`Gather(c0, raw, ix, base, nvu)`）成立 | 成立 |
| §0 L13–14：「语义零漂移 …… 只是 `e` 的定义域从 `[0,2048)` 缩到 `[0,256)`」 | ✘ 漏了读点 ②：`GatherMask(sel, ix.ReinterpretCast<int32_t>(), mk8…, true, **nvu**, {1,1,0,0}, selv)` ⇒ `sel[r] = ix[p_r]`，`p_r` 是**块内命中位置**，取遍 `[0, nvu)`（`nvu = valid`，最大 `NB`） | **分歧（致命）** |
| §2：`Gather(dst+d0, raw, ix, base, vc)`，`d0 = cbase` 元 | ✔ 与桩/真机 `Gather` 形态一致；`LocalTensor::operator[]` 在桩里是**子张量视图**（`p + pos`，元素域），本仓已有 `Gather(c0[dOff], …)`（`v335`）、`Duplicate(c0[nvu], …)`（`v424`）、`Adds(d2[off], c0[off], …)`（`v434`）先例 | 成立 |
| §2 L55–57：必须补 `SetFlag/WaitFlag<HardEvent::V_MTE2>(0)` | ✔ 必需，且**不是新形态**：同文件已有 3 对（L615–616 稠密臂、L803–804 fp16 门控臂、L1337–1338 扫描尾），L615 的注释逐字同理由「WAR：下一块的 DataCopy 不得覆盖 raw（Gather 是 raw 最后读者）」 | 成立 |
| §0 L12：「仍是标量 `SetValue`，只是少写 896 次」 | ✔ 造表代码一字未动，只改循环界 | 成立 |
| §4 兜底表：「WA ⇒ 尾块 `vc < T` 的 64/16 对齐没处理」 | ✘ 归一化到这条会**误导**：本包的尾块对齐沿用血统同一规则（fp32 补到 8 元素、fp16 补到 16 half），已验无恙；真因是读点 ② | 需订正 |

**本仓自己的注释早已写明读点 ②**：血统 `op_kernel/radius.cpp:1104-1106`（v373 的注释）
「两张表的读点只有 `Gather(...,nvu)`（L1121-1123，拆平面）与 `GatherMask(...,nvu)`（L1170，命中压实）」
⇒ PATCH §0 只引了「读到的下标恒 < min(n, NB)」这一半，把「两个读点」漏成了「一个读点」。

## 3. 证据链（三条，互相独立）

### 3.1 门禁：16/29 FAIL，且通过/失败的分界与 `T = 256` 严格吻合

`python -X utf8 -B build\_suite_vec.py v500-smallcell` ⇒ `RESULT: FAIL (16 个用例不一致 / 共 29)`

- `n = 256` 三格全 PASS（`ntab = 256 = valid`，表恰好造满）；
- `n > 256` 的 26 格里，**只有「被消费的命中全部落在块内位置 < 256」的格 PASS**：
  `r0-*`（零命中，`GatherMask` 一个元素都不输出）、`dense-*` / `fullk*`（前 `K` 个命中就在低位，
  `for (r < nh && cntq < kk)` 早退）、`n4097-d3-k64`（64 槽在低位填满）、`n1025-d3-k8`；
- 其余 16 格（稀疏 + 扫到高位命中）全 FAIL。

### 3.2 单变量隔离：只回退改点 A 一行 ⇒ 29/29 PASS

把 `const uint32_t ntab = (uint32_t)((n < T) ? n : T);` 一行换回血统的
`(uint32_t)((n < NB) ? n : NB)`，**改点 B 原封不动** ⇒ `RESULT: PASS (0 个用例不一致 / 共 29)`。
⇒ 改点 B 语义零漂移（分块 `Gather` 拼接 ≡ 整块 `Gather`，`V_MTE2` 配对充分）；
⇒ 16/29 的 FAIL **100% 归因于改点 A**。

### 3.3 算术指纹：错值恰好等于 `floor(真值 / NB) * NB`（= `nbase`）

`n4097-d2-k8`（`DD=2 ∧ !FP16 ∧ k=8<64 ⇒ NB = 512`）：`row0` 差异 **0** 槽，`row1` 差异 57 槽：

| 槽 | 标量链 A | 向量臂 B | 检验 |
|---|---|---|---|
| 0 | `(0, 1880)` | `(0, 1536)` | `floor(1880/512)*512 = 1536` ✔ |
| 1 | `(0, 3429)` | `(0, 3072)` | `6*512 ✔` |
| 3 | `(0, 3930)` | `(0, 3584)` | `7*512 ✔` |
| 9 | `(1, 792)` | `(1, 512)` | `1*512 ✔` |
| 40 | `(5, 308)` | `(5, 0)` | `0 ✔` |

`n16385-d2-k32` 同形（4478→4096、8467→8192、15752→15360 …）。
这正是 `ix[p] = 0` 的指纹：`g = nbase + (int64_t)(sel.GetValue(r) / (int32_t)(DD*4))`（血统 L1281），
而 `ix[256 … NB)` **从未被写**（桩的 UB 是 `static unsigned char g_vec_ub[192*1024]`，零初始化 ⇒ 读 0）
⇒ 所有位置 ≥ 256 的命中被记成「块首 `nbase`」。**这是确定性错误，不是竞争/对齐类偶发。**

## 4. 建议（按代价从低到高；每条都写明"改哪里/为什么/预期"）

### 方案 A（推荐，代价最低）：**撤回 `v500-smallcell` 的发炮资格，把这条线记作「已证伪」**

- 改动：无（本包留作证据，`NOTES.md` 已写 `⛔ 门禁 FAIL / 不得发炮`）。
- 理由：REPORT §5 的收益全部挂在「少写 896 次 `SetValue`」上；而少写的前提与"扫描段不动"**互斥**。
  继续调 `T`（256/512/1024）只是把「错多少格」变成「错多少槽」，不可能回到 PASS。
- 落档建议：`PATCH_v500.md` §1 与 §4 兜底表应加一行「读点 ② `GatherMask` 需要整块 `valid` 项」，
  避免下一个人再踩。

### 方案 B（想要收益就得扩围）：**让扫描段也按 `T` 分块**，把 `T` 从"表长"升级为"块内分块宽度"

前提：lead 明确授权**改扫描段**（本任务的硬约束不允许，故本次未做）。逐行方案：

1. 保留改点 A（`ntab = min(n, T)`）与改点 B（装载段分块）。
2. 在**查询内层**再套一层 `for (cbase = 0; cbase < valid; cbase += T)`（`cbase` 在外、查询在内 ⇒
   扫描序仍是「块升序 → 块内位置升序」，`RadiusPut2` 的写序不变）：
   - `alC = (uint32_t)(((vc + 63) / 64) * 64)`；
   - `Adds(d2, c0[d0], -yy0, alC)` / `Adds(tt, c1[d0], -yy1, alC)` /（DD=3）`Adds(tt, c2[d0], -yy2, alC)`
     —— 用 `c0[cbase]` 子视图，与 `v434` 的 `Adds(d2[off], c0[off], …)` 同形态；
   - `CompareScalar(mk8, d2, a.r2, CMPMODE::LE, alC)`；
   - `GatherMask(sel, ix.ReinterpretCast<int32_t>(), mk8…, true, **vc**, {1,1,0,0}, selv)`；
   - `g = nbase + **cbase** + sel[r] / (DD*4)`。**唯一新增的一处**就是 `+ cbase`。
3. 语义可证性：`cbase` 分块按位置升序推进，`nh` 逐块累加消费，`cntq < kk` 早退语义不变 ⇒
   输出的 `j` 序列与原整块扫描**逐项相同**（原实现也是"块升序 + 位置升序"）。
4. 代价 `[UNVERIFIED]`：每查询的 `CompareScalar`/`Adds`/`GatherMask` **调用次数** ×`ceil(valid/T)`
   （c1：`valid = 512`、`T = 256` ⇒ ×2），但**总 lane 数不变** ⇒ 新增的只是几道 ~35 cyc 的指令/同步，
   `ceil(valid/T)` 很小（c1 是 2，c3 的 `NB = 2048` 是 8）。预算：−896 写（≈ 4.67 µs）≫ 新增 ≤ 0.3 µs。
5. 风险与判据：**这是把"1 处表长"变成"扫描段结构"的改动，读数不再单变量可归因**；
   必须过 `_suite_vec` 29/29 → devlab `rc=0` → **OUTBIN 与 `v468` 逐字节对拍**（v383/v384 的教训：双门全绿仍 WA）
   → 本机积压尺 c3 ≤ 68.5 才有资格谈发炮。

### 方案 C（不推荐，但成本最低地"保住名字"）：**`T = min(n, NB)`，即什么都不改**

等价于把 `T` 设成 `NB`。PASS 但零收益 ⇒ 只会浪费一发额度，明确不建议。

### 方案 D（另一条活口，与本包正交）：**向量化造表**——`RE_TABLE_PROLOGUE` 已把它从"关闭"降级为"位置有罪"

`RE_TABLE_PROLOGUE` §1 的 4 个向量原语在最小内核里 `rc = 0` + 逐元素精确 ⇒「API 有罪」不成立，
只剩「位置有罪」。若 H 线的其余假设跑完，值得用**最小内核**先把"造表位置"洗清或坐实。
**本包不做这件事**（会引入第二个变量）。

## 5. 本次改动的精确行号清单（血统 → 本包）

| hunk | 血统 `op_kernel/radius.cpp` | 本包 `op_kernel/radius.cpp` | 行数 |
|---|---|---|---|
| 改点 A | `1109`（1 行） | `1110–1123` | 1 → 16（14 行注释 + `constexpr int64_t T = 256;` + `ntab = min(n,T)`） |
| 改点 B | `1201–1224`（`#else` 分支体，24 行） | `1215–1271` | 24 → 57 |
| （`#else` 本身） | `1200` | `1214` | 未改 |

- 血统内核：1 719 行 / 107 792 B / md5 `473BE1DA0185CCBD90AF6C8BBD6CC6F2`
- 本包内核：1 767 行 / **112 930 B** / md5 **`667BCB5AFAE5CB700A68914B8F41772A`**
- `op_host/**`（4 文件）、`CMakeLists.txt`、`README.md`、`radius_tiling.h`、`tiling_key_radius.h`：
  **逐字节未变**（`op_host/radius.cpp` 仍是 `8C80F94C845FDD5418C2F08B4BF946E2` / 8 842 B）

## 6. 边界自检：`RESULT: FAIL`，但**零条属于我**（必须写清楚，不许糊成 SCOPE OK）

`python -B handoff/gpt/tools/check_scope.py --check` ⇒ **`RESULT: FAIL`**。逐条核对（把脚本的 60 行截断
去掉重跑一遍取的完整清单）：

| 项 | 读数 |
|---|---|
| 基线时间 | `2026-11-20T20:19:30+0800`（远早于本次落地） |
| 分支 | `main` → **`overnight/radius-overnight-1121`** |
| HEAD | `c117274e0f` → `3aa8c8673a`（**非基线后继** ⇒ 报 reset/强改历史） |
| 越界改动总数 | **152** |
| 其中落在 `ops/` 下 | **0** |
| 分布 | `build/research/2dtile/_suite/` 86、`build/cell_diff/` 38、`build/` 17、`.secret/` 3、`.gitignore` 2、`2dtile/` 2、`bign/` 2 |
| 我的新增 | 全部记 `[INFO] 新增`：`ops/radius/v500-smallcell/**`（9 个文件）、`build/research/smallcell/IMPL_NOTES.md`、62 个套件产物 |
| 「新变体包缺 NOTES.md」WARN | **未触发**（我的包有 NOTES.md） |

⇒ **FAIL 的驱动量全部是其它会话在本会话之后对共享工作区的推进**（切分支、HEAD 前移、`build/` 与
`.secret/` 下的既有文件被改被删），**不是本包的越界**。要把它变绿只能回退别人的改动或重置分支 ——
这超出本子代理的授权，**我没有做任何回退/重置/git 操作**。
⚠️ 两个必须知道的连带事实：① `build/_suite_vec.py` 是冻结件，报「被修改」，**不是我改的**（mtime 21:22:52，
我只执行它）；② `build/research/2dtile/_case.txt` 是 `_suite_vec.py` 每次运行的固定落点，
**任何一次跑语义门都会改写它** ⇒ 这一条属于「跑了门禁就必然红」的工具固有副作用，请在上游把它列入白名单。

## 7. 自制器具与边界

- 只用了两个既有工具：`build\_suite_vec.py`（语义门）、`handoff\gpt\tools\check_scope.py`（边界自检）。
- **未跑** `build/_dlx.py`、`build/_devlab.py`（设备 401 已关），**未碰**判题平台，**未 git add/commit/push**。
- 一次操作事故（已修）：用 PowerShell `Get-Content -Raw | -replace | Set-Content` 试改内核，把 UTF-8 中文
  注释写坏 ⇒ 立刻从 `%TEMP%` 备份整文件还原并核对 md5。**教训：改 UTF-8 内核只用 `edit` 工具或
  Python `io.open(..., encoding='utf-8', newline='')`，不要用 PowerShell 的文本管线。**
