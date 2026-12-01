# v2122-t32-clean-c3c4c5

- **血统**：父包 `v2121-t31-combo`（T31，sid `6b0e178385ad43bbe07edcf9`，c6 Runtime Error），
  祖父包 `v2116-t29-combo`，c6 门控回退参照包 **`v2102-c3-csr-unlock`（T26，39.060 均分）**。
  - 父包 `v2121-t31-combo` md5（4 文件）：
    - `op_host/radius.cpp`: `276e5ffd02b766f26f6e89aec7cd1c27`（22 889 B）
    - `op_kernel/radius.cpp`: `d379de13ac74b1b64663cc8f5e9013a2`（299 356 B）
    - `op_kernel/radius_tiling.h`: `1036a15004028cf2b3069319c56a7618`（1 562 B）
    - `op_kernel/tiling_key_radius.h`: `afada4ae46bf3485043760dd0bd40bde`（3 430 B）
  - c6 门控回退参照 `v2102-c3-csr-unlock`（T26）md5：
    - `op_host/radius.cpp`: `e1073e93b2aeab2757612cb6dce7ff76`（22 111 B）
    - `op_kernel/radius.cpp`: `a4dc87618d64d969b7c6a545c047415e`（268 265 B）
    - `op_kernel/radius_tiling.h`: `1036a15004028cf2b3069319c56a7618`（1 562 B）
    - `op_kernel/tiling_key_radius.h`: `afada4ae46bf3485043760dd0bd40bde`（3 430 B）
  - 完整血统链 md5 锚点（供 `_prefire_check.py` A5/A8 对账，`v2116-t29-combo`）：
    - `op_host/radius.cpp`: `0fecb0d80f030b3da24c74daea503df4`
    - `op_kernel/radius.cpp`: `f215457a977a5f2d7104b04cf551a31f`
    - `op_kernel/radius_tiling.h`: `1036a15004028cf2b3069319c56a7618`
    - `op_kernel/tiling_key_radius.h`: `afada4ae46bf3485043760dd0bd40bde`
  - 本包 md5（提交口径）：
    - `op_host/radius.cpp`: `b5b6202a72dd6e83a660d9f0013ab8be`（22 362 B）
    - `op_kernel/radius.cpp`: `5f2bad9a18c3eb974b464f77cd4fdf79`（299 528 B）
    - `op_kernel/radius_tiling.h`: `1036a15004028cf2b3069319c56a7618`（1 562 B）
    - `op_kernel/tiling_key_radius.h`: `afada4ae46bf3485043760dd0bd40bde`（3 430 B）
    - 合计 326 882 B（< 390 000 B），CRLF = 0（4 文件全部 LF-only）。

## 唯一变量（止损发炮）

**把 T31 新增的 c6 放行门 `kAny` / `kAny_h` 全部回退到 T26（`v2102-c3-csr-unlock`）已验证门控，
其余 T31 已验证收益逐字保留。** 目的：T31（sid `6b0e178385ad43bbe07edcf9`）c6 报 `Runtime Error`
（ACL error 507015，与 40 核 kAny / C6-2 `qInO0` 查询面拆分的 32 B 对齐越界同源），
连累 c7/c8 被 `Skipped`；本包只拆掉这一个已知坏门，把 T31 已兑现的 c3/c4/c5 提速落地成 8/8 Pass。

逐文件、逐行（`v2122` 行号为改后行号）：

1. `op_kernel/radius.cpp` L3787–L3790：`RadiusGlobalCSR` 的
   `const bool kAny = (DD == 2) && !FP16 && (a.k >= 1) && (a.k <= 63) && (a.n >= 256) && (a.n <= 8192) && (a.m <= 163840);`
   → `const bool kAny = false;`
   —— `kAny == false` 时 L3802–L3810 的 `if (!kAny)` 分支**逐字**执行 T26 的旧形状门
   （`n >= 4096` / `m <= 131072` / `kW` 档 `k ∈ [9,31] ∧ n <= 8192` / `!kW` 档 `k >= 32`(fp32) 或 `k >= 16`(D=2∧fp16) 且 `k <= 2048`），
   即与 `v2102` 的 kernel 门控同形。c6 派生的 `kAny` 路径（含 C6-2 的 `qInO0` o0/o1 拆分）在运行期不再进入。
2. `op_host/radius.cpp` L101–L112：删除 `kAny_h`（`(dtype_x == ge::DT_FLOAT) && (d == 2) && (k >= 1) && (k <= 63)`）
   与 `kW_h = ((k & 3) != 0)`，恢复 `kW_h = ((k & 7) != 0)`；`csr_shaped` 的
   `n >= 4096`（原 `kAny_h ? 256 : 4096`）、`m <= 131072`（原 `kAny_h ? 163840 : 131072`）、
   `k <= 2048` 的 `!kAny_h` 附加项全部按 `v2102` 原样写回。
   —— host 侧到 `v2102` 的 diff 只剩注释（14 行 unified diff 内无代码行），即**门控表达式逐字同形**，
   避免 host 放行、kernel 拒绝（或反之）导致的实例空转与 tiling key 膨胀。

其余 T31 变量（c3/c4/c5 的 M1 Stage-5 行合并、`f16s` 格数 `sqrt(n/k)` 起步档、bulk 池装填、
`myf` 写游标折叠、us4 rollback、编译时间根治的 `if constexpr` / `noinline` / `RADIUS_CPU_SHIM` 隔离）
**一律保留、逐字节未动**（见上方父包 md5 与本包 md5 的差异只在上述两处）。

## 为什么不是已封方向 / 否掉记录

- 不涉及已闭线（造表向量化、FMA 融 `d2`、fp16 打包、块级 AABB、一维 F2 桶、标量 qgrid、
  写端预填/攒批、blockDim 四扫、kernel type 死门）——一个都没碰。
- **否掉方向（本发证据）**：T31 的 c6 `kAny = (k ∈ [1,63])` 放行 + C6-2 `qInO0` 查询面拆分
  **在本轮判题机上判负**（c6 `Runtime Error`，ACL 507015）。按「一个 RE 不是时间数据点」纪律，
  这条不写成"c6 变快/变慢"，只写成"该门控在本形状上不安全，整体撤出，留待带对齐验证的单独一发"。
- 不采用任何未测原语或跨核重排；不新增 scratch/GM 工作区（`workspace = 0` 保持）。

## 预期增益与预登记判据 `[UNVERIFIED]`

- 预期 `[UNVERIFIED]`（本机无 NPU、无判题额度，以下全部为预期，不是实测）：
  **8/8 Pass**，逐格约
  c3 ≈ `61.6 µs`、c4 ≈ `415.7 µs`、c5 ≈ `195.4 µs`、c6 ≈ `218.9 µs`（回退到 T26 的标量链读数）、
  c1/c2/c7/c8 ≈ `7.1 / 6.9 / 7.2 / 7.0 µs`
  ⇒ 均分 **~40.5+**，高于 T26 `39.060`。
  - 依据：c3/c4/c5 直接取 T31 同刻已 Pass 的读数（`61.608 / 415.748 / 195.414`），c6 取 T26
    （`v2102`，sid `6b0d5fa985ad43bbe099d529`）的 `218.888 µs`（因为 `kAny` 关闭后 c6 走的正是那条链）。
  - 自算旁证（同一套 tbest）`6.85` 量级：c3 `70.6→61.6` 单格 +4.4 分，c4 `452.4→415.7` +0.8，
    c5 `201.2→195.4` +0.5 ⇒ 相对 T26 约 `+0.7` 分；若窗口偏快（c1/c2/c7/c8 同向改善）可到 `40.5` 一档。
    两套口径的差只来自 tbest 跑步机与 µs 窗口，**不得**事后择一记账，一律以判题机返回值复算。
  - 反证条件：若 c6 仍非 Pass（说明坏门不止 `kAny`），或 c3 > 65 µs / c4 > 440 µs / c5 > 205 µs
    （说明 T31 的 c3/c4/c5 收益没随门控回退一起保留），或出现任何 RE/Compile Error ⇒ 本发判负。
- 预登记判据（发炮前写死，判题后不许改）：
  1. 8/8 全 Pass 且判题机无 RE / 无 Compile Error；
  2. c3 ≤ `62.5 µs`、c4 ≤ `420 µs`、c5 ≤ `197 µs`（允许 T31 同刻读数 ±1.5% 窗口漂移）；
  3. c6 落在 T26 读数 `±2%`（`214.5–223.3 µs`）内 —— 这是"坏门已撤干净"的判据；
  4. 衍生均分 > `39.060`（T26）。四条全中才算止损成功；任一不中则按第 3 步拆下一发。

## 本地门禁记录（本机，只证语义/静态合规，不是性能证据）

- 静态合规：4 文件齐、合计 326 882 B（< 390 000 B）、CRLF = 0、`workspace = 0`、无禁项/无无符号强转。
- `python -X utf8 -B build/_prefire_check.py v2122-t32-clean-c3c4c5` ⇒ 见下方「发炮前自检」小节。
- `python -X utf8 -B build/_suite_vec.py v2122-t32-clean-c3c4c5` ⇒ **A 列编译 OK / B 列编译失败**
  （23 条 error，全部在 `_tu_..._B.cpp`：冻结 shim `build/research/2dtile/shim2dt.h` 缺
  `HardEvent::MTE2_S`、`Sort32`/`MrgSort`/`MrgSortSrcList` 与一个 `Cast` 重载）。
  父包 `v2121-t31-combo` 与祖父 `v2116-t29-combo` 是**同一族** error ⇒ **是本机冻结 shim 的既存缺口，
  与本包改动无关**（日志：`build/v2122_suite_vec_log.txt`）。因此该 29 用例改用下面的等价跑法取证。
- `python -X utf8 -B build/v2122_verify.py` ⇒ 四段全绿（本机 CPU 模拟，只证语义/门控）：
  - 0) 门控等价：host `kW_h`+`csr_shaped` 与 `v2102-c3-csr-unlock` 去注释后**逐字相同**（498 B）；
    kernel `kAny == false`，`if (!kAny)` 块内五道形状闸与 `v2102` 逐字同形；
  - 1) us4 8 例（c1/c7 单批 + c2/c8 多批 seg）逐字节 PASS；
  - 2) **40 线程真同步 CSR 25 例**：c3/c4/c5 及 v2102 `kW` 对照档共 12 例 `ok=40/40`、
    c6 派生档共 13 例 `ok=0/40` 一致回退；全部 `A==B` 逐字节相同、`unwritten=0/0`、`viol=0`、`Σnq==m`；
  - 3) `_suite_vec` 的 29 用例矩阵（A 标量链 vs B 向量臂，生成的 TU 里补 `SORT_STUB` +
    `HardEvent::MTE2_S→MTE2_V`，**不动冻结文件**）⇒ bn=1 与判题拓扑 bn=40 各一遍，
    **58/58 次逐字节相同**（日志：`build/v2122_verify_out/log_full.txt`）。

## 提交记录

- T32 提交：`sid = 6b0e2ede85ad43bbe0ba9d7b`（判题机时间 `2026-12-01T02:20:14.712Z` = 本地 `10:20:14 +08:00`，
  `tools/cannjudge.py submit --problem radius --dir ops/radius/v2122-t32-clean-c3c4c5`）
- 判题结论：**8/8 Pass**（`status=Pass`，`testcase_status` 8 格全 `Pass`，`precision_ratio` 全 `1`，
  无 Runtime Error、无 Compile Error）。
- 逐格 µs（判题机读数）：c1 `7.187` / c2 `6.880` / c3 `62.529` / c4 `415.840` /
  c5 `194.671` / c6 `190.468` / c7 `7.314` / c8 `7.407`
- 衍生均分（`build/_read_shot.py 6b0e2ede85ad43bbe0ba9d7b` 现场复算；tbest =
  `[5.130, 4.477, 32.367, 82.826, 67.390, 34.024, 5.197, 4.660]`，与 T26 那发**同刻同一套**）：
  **38.62**（vs T26 `39.060` ⇒ **−0.44**）。
  逐格 t/tbest：`1.40× / 1.54× / 1.93× / 5.02× / 2.89× / 5.60× / 1.41× / 1.59×`。

### 预登记判据对照（判题后回填；上面「预登记判据」原文一字未改）

| # | 判据（原文口径） | 判题机读数 | 结论 |
|---|---|---|---|
| 1 | 8/8 全 Pass、无 RE / 无 Compile Error | 8/8 Pass | ✅ 中 |
| 2 | c3 ≤ 62.5 / c4 ≤ 420 / c5 ≤ 197 µs | 62.529 / 415.840 / 194.671 | ⚠️ c4/c5 中；**c3 比字面上限高 0.029 µs**（+0.05%），但在判据括注「T31 同刻 ±1.5% 窗口」内（`61.608×1.015 = 62.532`）⇒ 两种口径不事后择一，原样记录 |
| 3 | c6 ∈ T26 ±2%（214.5–223.3 µs） | **190.468** | ❌ 未中，**方向是变快 −13.0%** |
| 4 | 衍生均分 > 39.060 | **38.62** | ❌ 未中（−0.44） |

**判据 3 的偏离解释（不是坏门残留）**：c6 判题格（`D=2 / fp32 / k<64 / n<8192`）在 `kAny=false` 后
确实不再进 `RadiusGlobalCSR`（本机 `build/v2122_verify.py` 第 2 段 13 例 `ok=0/40` 一致回退、`A==B`），
但 T31 保留的 kernel 收益（bulk 池装填、`myf` 写游标折叠、M1 行合并、us4 rollback）同样作用在回退路径上
⇒ 比 T26 同格 `218.888` 快 `28.4 µs`。原判据隐含"回退后逐字等于 T26 的链"，这个假设被证伪；
**该格是收益、不是风险，故不触发"拆下一发"**。

**判据 4 未中的归因（与 T26 同刻 tbest 逐格相减）**：T31 保留的 kernel 加代码在**四个 µs 格**上收税 ——
c1 `6.853→7.187`（+4.9%）、c2 `6.667→6.880`（+3.2%）、c7 `7.233→7.314`（+1.1%）、
c8 `6.967→7.407`（+6.3%），四格分合计 **−10.00**；而 c3 `+3.92` / c4 `+0.80` / c5 `+0.60` / c6 `+1.17`
合计 **+6.49** ⇒ 净 −3.51 单格分 = **−0.44 均分**。
⇒ 这是 AGENTS §5 第 5 条「加代码会惩罚没碰的 shape」的又一次实证，**不是 `kAny` 回退本身引入的回归**
（回退只改门控，四个 µs 格的门控表达式与 T26 逐字相同）。止损的价值要这样读：T31 是
**c6 Runtime Error + c7/c8 Skipped**（其 5 格衍生均分 38.09，按 8 格等权计 0 折算 ≈23.8，估算），
本包把 T31 的 c3/c4/c5（＋意外到手的 c6）收益落地成 **8/8 Pass** 并坐实「T26 仍是现行最优 → 下一发应
从 T26 出发只叠 c3/c4/c5/c6 四条内核收益，把 µs 四格的税单独隔离」。
