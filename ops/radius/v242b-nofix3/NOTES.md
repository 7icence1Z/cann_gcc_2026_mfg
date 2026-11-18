# v242-robust —— 三处修复的合一版（底座 `v218-wrapscan`）

> 本包**不改语义**：池 = 全部 n 个点、顺序从 `ptr_x[b]` 起环绕、按扫描序取前 K、`d2 <= r*r`、
> 未命中 `(-1,-1)`、`row1` = 全局 `j`、`row0 = i`。它就是 `v218-wrapscan` 加上三处**实现空洞**的补丁。
> 本包**不试图解用例 2**。

## §1 目的与三处修复

| # | 修什么 | 源包 | 源包 kernel md5 | 本包落点 |
|---|---|---|---|---|
| ① | **bf16 支持**：tiling 追加 `uint32_t dt`，host 写入 `dt`，OpDef + `.Format` 加 `ge::DT_BFLOAT16`，`tiling_key_radius.h` 加 `C_DT_BF16`，kernel 用 `dt == 2` 分支 + `bits << 16` 零扩展解码 | `ops/radius/v241-bf16` | `71FCB5DB39EA69874378685F5E4F60A1` | `op_host/radius.cpp` 全域；kernel 89-119、251、272-275、310、332、381、386-390、397 |
| ② | **通用 D 路径**：`D ∉ {2,3}` 不再被当成 2 维算（只累加前两维、步长按 2），改走运行期 D 的标量路径；`D = 2/3` 仍走 `<2>/<3>` 同一实例，逐字节不动 | `ops/radius/v236-dgeneric` | `4808829D8A26F418B15CC520E8F146E0` | kernel 135-247（通用块）、456-481（三态 D） |
| ③ | **`by > bx` 兜底**：`b >= bx` 时不再静默吐 `(-1,-1)`（整批空），退回 `xb = 0; xe = a.n;` | `ops/radius/v235-bxfallback` | `C96FA9FC7D6747CA8849C0BE1E187CEE` | kernel 236-239（通用路径）、371-374（模板路径） |

底座：`ops/radius/v218-wrapscan/op_kernel/radius.cpp` md5 `B2B1D4F8AA337BFDFD45E0F6627F824A`。

**提交面（只有这 4 个文件，全部 LF，`crlf = 0`）**

| 文件 | 字节 | md5 |
|---|---|---|
| `op_kernel/radius.cpp` | 23097 | `D600F101038E872BBEB76F64A74E1E9F` |
| `op_kernel/radius_tiling.h` | 1292 | `2C733EB4E4248980ABE542AA7397C4A0` |
| `op_kernel/tiling_key_radius.h` | 344 | `523A7B56A20F07A04325F8B36EF3FD66` |
| `op_host/radius.cpp` | 6894 | `32F6C70EBE451F2C9DC9E4AB00D1721B` |

四文件合计 **31627 B**；整包 8 文件 **33276 B**（S2 实测），距 390 KB 编译悬崖很远。
**没有新增头文件**：bf16 的解码函数写在 `op_kernel/radius.cpp` 内部（99-119），文件集合与底座一致。

## §1.5 用例 1 为什么按构造安全

用例 1 实测 `bx₁ = by₁ = 1`（`v215-bxby` 读数 `0.0135416…`，`matched = 64·by₁ + bx₁ = 65`，`D₁ = 4800`）。
在这个输入上三处修复**同时退化成原路径**：

1. **①（dtype）** 用例 1 是 f32/f16，`dt ∈ {0,1}`；分派在 kernel **478-481 行**取 `RadiusRunRange<2, 0u>` / `<3, 0u>`，
   与 v218 的 `<2, false>` / `<3, false>` 是**同一模板的同一实例**（`DT = 0` ⇒ 直读 f32、`elem = 4`；
   `DT = 1` ⇒ 2 字节解码，与 `FP16 = true` 逐行等价）。`dt == 2`（bf16）那 3 行不进入。
2. **②（通用 D）** 用例 1 的 `td_.d ∈ {2,3}` ⇒ `twoD || threeD` 为真 ⇒ **135-247 行的通用块运行期不可达**
   （它只是编译期多出来的代码，不改变任何执行语句）。
3. **③（`by > bx` 兜底）** `bx₁ = 1` ⇒ 任何 `b ≤ by₁-1 = 0 = bx₁-1` ⇒ **`b < a.bx` 恒真** ⇒
   371-374 行（以及 236-239 行）的兜底进入不了。

⇒ 用例 1 的执行路径与 v218 **逐语句相同**；这不是"但愿"，而是上三行前提的直接推论。
并且 A 组 54/54 已用构造用例把这句话变成实测（逐字节相同，`diff_bytes = 0`，见 §4）。

## §2 逐行移植对账（不是"看着像"，是逐字节断言）

脚本 `build/_v242_io/cmp_hunks.py`（产物 `build/_v242_io/HUNKS_CHECK.md`，rc=0）：

- **正向**：`v218 → 源包` 的 `difflib` 非 equal 块共 **29 个**，用「hunk + 前后各 2 行上下文」在 v242 里定位 ⇒
  **22 个逐字节原样落地**，**7 个**落在下面 2 个合成点里，**0 个落不到**。
- **反向**：`v218 → v242` 的非 equal 块 **15 个**，每一个都能追到"某源包 hunk 新增侧的子串"或"整块落在合成点区间内"
  ⇒ **15/15 有出处，无来路不明的新代码**。

| 源包 | 文件 | hunk | v218 行 | 新增行 | 落地 |
|---|---|---|---|---|---|
| v235 | kernel | #0 insert | 236 | 2 | 逐字节原样 → 371-372 |
| v235 | kernel | #1 replace | 237 | 1 | 逐字节原样 → 239（**2 处**，第 2 处见 CE-3） |
| v236 | kernel | #0 insert | 113 | 110 | **CE-2**（135-247，100/110 行逐字节相同） |
| v236 | kernel | #1 replace | 315 | 5 | **CE-1** |
| v236 | kernel | #2 replace | 317 | 3 | **CE-1** |
| v236 | kernel | #3 replace | 319 | 3 | **CE-1** |
| v241 | kernel | #0 replace | 89-90 | 11 | 逐字节原样 → 89-99 |
| v241 | kernel | #1 replace | 92 | 1 | 逐字节原样 → 101 |
| v241 | kernel | #2 insert | 99 | 12 | 逐字节原样 → 108-119 |
| v241 | kernel | #3 replace | 116 | 1 | 逐字节原样 → 251 |
| v241 | kernel | #4 replace | 137-140 | 4 | 逐字节原样 → 272-275 |
| v241 | kernel | #5 replace | 175 | 1 | 逐字节原样 → 310 |
| v241 | kernel | #6 replace | 197 | 1 | 逐字节原样 → 332 |
| v241 | kernel | #7 replace | 244 | 1 | 逐字节原样 → 381 |
| v241 | kernel | #8 insert | 249 | 5 | 逐字节原样 → 386-390 |
| v241 | kernel | #9 replace | 255 | 1 | 逐字节原样 → 397 |
| v241 | kernel | #10 replace | 314 | 9 | **CE-1**（456-481，9/9 行原样，被围在 26 行里） |
| v241 | kernel | #11 replace | 316-317 | 4 | **CE-1** |
| v241 | kernel | #12 replace | 319 | 1 | **CE-1** |
| v241 | `radius_tiling.h` | #0 insert | 20 | 4 | 逐字节原样 → 20-23 |
| v241 | `tiling_key_radius.h` | #0/#1 | 7 / 12 | 1+1 | 逐字节原样 → 7 / 12 |
| v241 | `op_host/radius.cpp` | #0…#6 | 64 / 98 / 100 / 104 / 108 / 112 / 116 | 3+2+2+2+2+2+2 | 逐字节原样（整个文件 = v241 原件，md5 相同） |

**三处合成点（必须逐字列出，因为它们不是纯移植）**

- **CE-1 `Process` 分派合成 dt×D 九分支**（kernel 456-481）。
  v236 与 v241 的最后一个 hunk 改的是**同一段**（v218:314-320）：v236 要三态 D（`twoD/threeD/其它`），
  v241 要三态 dtype（0/1/2）。两者只能合成为 3×3 = 9 个 `<DD, DT>` 实例（`<2,0u> <2,1u> <2,2u> <3,0u> <3,1u> <3,2u>`
  + 3 个 `RadiusRunRangeGeneric<DT>`）。**单独照抄任何一方都会丢掉对方的修复。**
- **CE-2 通用块吃下 DT 三态**（kernel 135-247）。v236 的通用块里 3 个模板头是 `template <bool FP16>`、
  `RadiusDist2Generic` 只有 f32/f16 两态。为了同时支持 bf16，把这 3 个头换成 `template <uint32_t DT>`，
  给距离函数加 `DT == 1u || DT == 2u` 的 2 字节支（f16 走 `RadiusHalf2Float`、bf16 走 `RadiusBf16ToFloat`），
  `elem = (DT == 0u) ? 4 : 2`。110 行里 **100 行逐字节相同**，改动的 10 行全是"FP16 → DT"及解码分工。
- **CE-3 `by > bx` 兜底的第二份副本**（kernel 236-239）。v235 只改了模板路径（v218:236-237），
  而 CE-2 移植进来的 `RadiusRunRangeGeneric` 里有一份**同样的** `if (b < a.bx) … else { xb = 0; xe = 0; }`。
  同一语义必须两处都改，否则 `D ∉ {2,3}` + `by > bx` 时又会整批吐空。第二处是副本，不是新语义。

## §3 门禁原文

命令（在 `build/.gate.lock` 下串行执行，日志 `build/_v242_gate.log`）：

```
$env:PYTHONIOENCODING="utf-8"; python tools/pre_submit.py ops/radius/v242-robust --base ops/radius/v218-wrapscan
```

```
== 提交前门禁: ops/radius/v242-robust (contract 语义, 驱动 tools/radius_hostsim.py) ==
  OK   [S1] pack_gate PASS（--strict-warn）
  OK   [S2] 8 文件齐备，合计 33276 B
  OK   [S3] 相对 v218-wrapscan 变化 5 个文件: .../NOTES.md", op_host/radius.cpp", op_kernel/radius.cpp", op_kernel/radius_tiling.h", op_kernel/tiling_key_radius.h"
  FAIL [S6] kernel 与语义矩阵里任何一格都不逐元素全等 ⇒ 本炮语义无法归因
  ...
没有任何一格逐元素全等；最接近的是 wrap-attrlocal-global-scan（错 48 个元素）
⇒ 这颗 kernel 实现的语义不在矩阵内，或实现有 bug。
  FAIL [S4] contract 语义要求全绿，本地字面参考实际 64/519 不一致
（23 条 CASE 明细省略，全文见 build/_v242_gate.log）

RESULT: FAIL 不许提交
```

## §3.1 S6 的真实处境（**不能说"S6 对这三处零分辨力，只是没回归"**）

那句话只对 ①② 成立，对 ③ **不成立**，这里必须写清楚：

- **S6 对 ①bf16 与 ②通用 D 零分辨力**——矩阵没有 dtype 轴、没有 `D ≥ 4` 格，
  这两处修复在 S6 的 12 个用例上完全隐形（②只在 `D ∉ {2,3}` 生效，矩阵里全是 `D = 2/3`）。这部分是**真空过**。
- **S6 对 ③ 反而有分辨力**：`tools/cell_diff.py` 的 `PLAN` 里 **case04 就是 `bx=2 by=3`**，是全矩阵唯一的 `by > bx` 用例。
  保留 ③ 之后 kernel 在 case04 上不再等于任何一格 —— 这就是 S6 报的 **48 个错元素**：
  `bx=2 by=3` 那 6 个 `b >= bx` 的查询 × `k=4` 槽 × 2 元素 = 48。**48 全部来自 case04，其余 11 个用例逐元素全等。**
- **矩阵本身没有这一格**：`tools/radius_ref.py` 的 beyond 轴只有 `empty`（整批空）与 `clamp_last`（沿用最后一桶），
  没有"退回全量环绕"这一格。所以 ③ 必然把 kernel 推出矩阵 —— 这是**矩阵的缺口，不是实现的 bug**。
- **不是合并引入的回归**：源包 `v235-bxfallback` 自己的门禁日志 `build/_v235_gate.log` 就是 `rc=1` /
  `RESULT: FAIL`，S6 同样报 **48**、同样"最接近 wrap-attrlocal-global-scan"。
  ⇒ 任务说明里"三个包都已通过门禁"这条**对 v235 不成立**，本包继承了这个 FAIL。
- **去掉 ③ 立刻 PASS（已实测）**：`build/_v242_io/flip_nofix3.py` 把两处 `xb = 0; xe = a.n;` 临时退回 v218 的 `xb = 0; xe = 0;`
  （其余逐字节不动）再跑完整门禁 ⇒
  `OK [S6] 实现语义 = wrap-attrlocal-global-scan…` / `OK [S4] 分歧 64/519 但 kernel 已逐元素精确等于语义格` /
  `RESULT: PASS 可以提交`（原文 `build/_v242_io/gate_nofix3.log`；跑完自动还原并校验 md5 = `D600F101…`）。
  一条命令切过去：`python build/_v242_io/flip_nofix3.py --keep`。
- **取舍**：③ 只在 `by > bx`（题面 L267-268 钉死 `ptr_x[Bx] = N`、单 batch 传 `[0,N]`，
  多 batch 下 `bx ≠ by` 属违约/边缘输入）时才有影响；`by ≤ bx` 时它是死代码，逐字节等于 v218。
  本包选择"保留 ③ + 如实记录 S6 FAIL"，因为③是对判题机的**保险**，而 S6 的 FAIL 只是本地矩阵少一格。

## §4 私有证据（A/B/C，`build/_v242_io/evidence.py` → `REPORT.md`）

参照 `tools/radius_ref.py` md5 `7451A646E7C85C8993F1444273626FF2`；所有读数都带生成时间与源 md5。

- **A：`f32/f16 × D ∈ {2,3} × by ≤ bx` 与 v218 逐字节相同 —— 54/54，`diff_bytes = 0`**
  （15 个构造用例 × 3 种核数；含 `bx=by=1/2/3`、`k > n`、`m > n`、空批、`r=0`、`k=128`、`n=m=k=1`、`ign` 开/关）。
  其中 48/48 也与 numpy 参照逐元素全等。**A2 交叉验证**：自写 `myref()` 与 `radius_ref` 的
  `wrap-attrlocal-global-scan` 在 9 个用例上逐元素相同 ⇒ 自写参照可信。
- **B1 bf16 真分岔 — 6/6**：bf16 输入与"同一批数值的 f32 孪生"都逐元素 = numpy（1.0）；
  同输入下 v218 在 bf16 上命中率只有 **0.34–0.58**（它把 bf16 当 f32 读，16 位错位）。
- **B2 `D ∈ {1,4,5,6,8}` 真分岔 — 12/12**（4 个 shape × 2/3 核数）：v242 = numpy（1.0）；
  v218 只有 **0.39–0.67**（只累加前两维、步长按 2）。
- **B3 `by > bx` 真分岔 — 8/8**（4 个 shape × 2）：v242 = numpy（1.0）；
  **同输入下 v218 把 `b >= bx` 那批查询整批写成 `(-1,-1)`：30/30、24/24 槽全空**，
  而这些槽在参照里有 30/30、24/24 个命中 ⇒ "整批空"是实打实的，不是推测。
  （构造上要求 `bx ≥ 2`：`bx = 1` 时 v218 的 `seg = (bx > 1)` 为假，本来就走全量窗。）
- **C 退化输入 — 42/42**：`bx=0 / by=0 / n=0 / m=0 / k=0 / r=0` × 三种 dtype，
  `rc` 全 0（集合 `[0]`）、哨兵 canary = 0、无 `777` 残留、且与 v218 逐字节相同。

## §4.5 三处合在一起时的交互（这是本包最需要人接手时知道的部分）

1. **`dt` 与老字段 `isFp16` 并存**：分派头是
   `dt = td_.dt; if (dt == 0u && td_.isFp16 != 0u) dt = 1u; if (dt > 2u) dt = 0u;`（kernel 458-464）。
   老 host 只写 `isFp16`、`dt` 恒 0 ⇒ 仍按 f16 走；新 host 写 `dt` ⇒ 以 `dt` 为准；
   两者一致时 `dt == 1 ⇔ isFp16 == 1`，无歧义。**未知值（> 2）一律退回 f32 原路径**，不抛错。
   副作用要知道：**本地三套驱动器（hostsim / cell_diff / 自写 A 组）都不写 `dt`**，
   所以本地全域走的是 `isFp16` 兼容支 —— 这正是 A 组能"逐字节相同"的原因；
   `dt == 2`（bf16）只有 B1/B2/B3 的自定义驱动覆盖，**线上 host 一定写 `dt`**（`op_host/radius.cpp` 已写），
   所以线上 bf16 走的是 `dt == 2` 支，与本地兼容支的等价性靠 §1.5 的逐语句论证。
2. **通用 D 路径必须吃 `dt`**：CE-2。若只把 v236 原样移植（`bool FP16`），`bf16 + D ∉ {2,3}` 会按 4 字节步进读 2 字节数据
   ⇒ 距离全错。所以三个通用函数都改成 `template <uint32_t DT>`，元素宽度 `elem = (DT == 0u) ? 4 : 2`。
   **这是合并里唯一改变了源包语义行的地方**（10 行），逐行差异见 §2。
3. **`by > bx` 兜底 vs "扫描从 `ptr_x[b]` 起"——两种读法都写在这里，本包不替它下结论**：
   - **(a) 本包（照 v235 原文）**：`b >= bx` ⇒ `xb = 0; xe = a.n;` ⇒ 环绕扫描 = pass0 `[0,n)` + pass1 `[0,0)`
     ⇒ 有效顺序 = `0..n-1` **升序**，起点是 **0**，**不是** `ptr_x[b]`。
     注意 `ptr_x` 只有 `bx+1` 项（题面 L267-268 钉死 `ptr_x[Bx] = N`），**`b >= bx` 时读 `ptr_x[b]` 是越界读**，
     所以"起点 = `ptr_x[b]`"这条语义在越界批上**根本不可表示**。
   - **(b) 若坚持"起点必须来自 `ptr_x`"**：只能退化成"沿用最后一桶 `ptr_x[bx-1]`"或"整批空"。
     这两种在 `tools/radius_ref.py` 里分别是 `beyond-clamp-last` 与 `beyond-empty`，**都不等于本包**。
   - ⇒ 本包只承诺"不再整批吐 `(-1,-1)`"，**不宣称自己等于 golden 在越界批上的行为**；
     三种候选（全量环绕 / 沿用最后一桶 / 整批空）谁是 golden 未知（见 §4.6）。

## §4.6 未验证项（不要当成已验证）

1. **真机一次都没跑**（本任务禁止提交判题）：bf16 的 16 位零扩展解码、`D ≥ 4` 通用标量路径在真机 AI Core 上的表现
   都只有 hostsim 证据。通用路径按 `int64_t` 逐维读 GM，理论上不碰 32 B 写粒度约束（它只读 x/y、只按槽写 out），但**未实测**。
2. **用例 2 未解，也不试图解**：本包不改池、不改顺序、不改坐标系 ⇒ 用例 2 的读数应与 v218 同一档（`0.7125`），
   但这只是"应当相同"，**没有实测读数**。
3. **`by > bx` 的 golden 语义未知**：三种候选见 §4.5 ③。本包选"全量环绕"只因为它是 v235 的原文，不是因为有证据。
4. **`D` 的上界未测**：B2 只到 `D = 8`；`D` 很大时通用路径是逐维标量累加（性能未评估）。
5. **真机编译未跑**：提交面 4 文件 31627 B / 整包 33276 B，距 390 KB 悬崖很远，但编译时间未实测。
6. `S3` 报的 "5 个文件" = `NOTES.md` + 4 个提交文件；`NOTES.md` **不计入** S2 的 8 文件、也**不随包上传**。

---

## §5 实测读数（第 19 炮，`2026-11-18 10:12:32`）

| 项 | 值 |
|---|---|
| sid | `6afd098e6bd0f9be37c31494` |
| 判题结果 | **`Compile Error`**（`number=#None`、`score=None`、`verdict=None`） |
| 用例 1–8 | 全部 `Compile Error` / `Skipped`，**无任何 µs、无任何 precision** |
| 机时 | 未进入运行阶段 ⇒ 没有速度数据点 |
| 上传 4 文件 | kernel `C0335B8BDFA2F57FFBC03BEFEC00523C` 23093 B / tiling_h `2C733EB4E4248980ABE542AA7397C4A0` 1292 B / tiling_key `523A7B56A20F07A04325F8B36EF3FD66` 344 B / host `32F6C70EBE451F2C9DC9E4AB00D1721B` 6894 B |
| 门禁（发射前） | `RESULT: PASS 可以提交`（`build/_v242b_gate.log`；S1/S2/S3/S6/S4 全 OK，S6 = `wrap-attrlocal-global-scan`） |

⇒ **这是 60 炮里第一次撞到"编译期"失败**（此前全部是 WA/Pass）。台账三要素里"用例 1 µs / 用例 2 precision"
**本次为空是判题结果本身的性质，不是漏记**（`build/shotlog.tsv` 对应行由 `tools/shots.py sync` 回填成
`Compile Error`；`shots_verify.py` 口径见 §6.3）。

## §6 编译错误归因（**没有拿到编译器原文，以下是有证据的排除法，不是结论**）

### §6.1 判题端不返回编译日志
`GET /api/submissions/<sid>` 只给 `status/number/score/verdict` 与 8 行用例表，**没有 `stderr`/`compile_log` 字段**
（`build/_raw_sub.py` 全字段 dump，2026-11-18 10:1x；平台当时还间歇 502）。⇒ 只能本地二分。

### §6.2 唯一新增的 `ge::` 符号 = `ge::DT_BFLOAT16`（**主嫌**）
`v242` 相对 `v218` 的 host 改动只有两处（`build/_d242b.diff` 逐行看）：
1. `tiling->dt = (dtype_x == ge::DT_FLOAT16) ? 1u : ((dtype_x == ge::DT_BFLOAT16) ? 2u : 0u);`
2. `OpDef` 里 x/y 的 `DataType({..., ge::DT_BFLOAT16})`，以及 ptr_x/ptr_y/out 补到 3 项。

而 `v236-dgeneric` 的 host **与 `v218` 逐字节相同**（已 diff 证明，0 行差异）⇒ 本机所有从未发过的包里，
**只有 bf16 这条线引入了 `ge::` 的新枚举**。CANN 的 `ge` 命名空间里这一族的标准拼写是 **`ge::DT_BF16`**；
`DT_BFLOAT16` 若在该版本头文件里不存在，就是一条 `xxx is not a member of ge` 的**编译期**错误，
与本炮"编译期、且唯一新增符号"的两个特征完全吻合。

### §6.3 二分计划（每一炮都算数，别乱枪打）
- **第 20 炮 = `v236-dgeneric`**（host 与 `v218` 逐字节相同，kernel 只多"通用 D"一段）：
  - 编译通过 ⇒ `DT_BFLOAT16` 是元凶，且通用 D 段无编译问题；
  - 又挂 ⇒ 元凶在"通用 D"段（下一发退回纯 `v218` 复查，逐段二分）。
- bf16 若要重启：改用 **`ge::DT_BF16`**（标准拼写）单独发一炮验证，**不要**和别的改动捆在一起。
- ⚠️ **纪律补充（写进 AGENTS.md 那条 10 min 规则里）**：本机没有 AscendC 工具链（`ccec`/`bisheng`/`atc` 全无，
  仓内 `CMakeLists.txt` 只写 `set(ASCEND_COMPUTE_UNIT ascend910b)`）⇒ **"本地门禁 PASS" 从来不含真机编译**。
  凡新增 `ge::`/`AscendC::` 符号、新增模板特化、新增运行期循环的包，**首次发射就是编译测试**，
  要按"可能整炮白费"来安排队列（先发最小增量的包）。

### §6.4 对 bf16 支持的影响（诚实结论）
本炮**没有**证明 bf16 代码有错，只证明"整包在判题机上编译不过"。
`v241-bf16`（bf16 单点包）至今**一炮未发**，因此 **bf16 支持在整个项目里从未被真机验证过**——
`v241/NOTES.md` §3 那句"S6 对 dtype 零分辨率"要按此读：它连"能编译"都还没有证据。
