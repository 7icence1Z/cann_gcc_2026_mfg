# v1690-wsprobe —— workspace_bytes 到底值多少钱

**一句话**：在**一次提交**里让 c7 申请 4 MB、c8 申请 256 KB 的 workspace，其余六格维持 0，
把 `AGENTS.md` §3 ② 里那条**从未被测过**的「非零 workspace ⇒ 实测 +920~1020 µs」变成一次
**同发差分测量**。本包是一个**纯度量包**，不指望提分；它的价值是决定「空间索引（CSR 桶表）」
这条唯一的 6.85×/9.93× 路径**能不能建**。

> **sid：未发**
> 所有时间/分数一律 `[UNVERIFIED]`。本包没有任何判题机读数。

---

## 1. 血统与实测 md5

| 文件 | 基线 `ops/radius/v940-c2vec` | 本包 `v1690-wsprobe` | 差异 |
|---|---|---|---|
| `op_kernel/radius.cpp` | 134 063 B / `3FDCDA816CE866E4E122719D2524F237` | 135 747 B / `5B646E78ED084EF6798640A372CFBF89` | +17 行（全在入口 L2197–2213） |
| `op_kernel/radius_tiling.h` | 1 562 B / `1036A15004028CF2B3069319C56A7618` | 1 804 B / `C1E844A211C2C9084AF386D1F5491F4F` | +3 行（末尾追加 1 字段） |
| `op_kernel/tiling_key_radius.h` | 322 B / `617ECDA0A215F355F7493123EB2FEFC3` | 322 B / `617ECDA0A215F355F7493123EB2FEFC3` | **字节相同** |
| `op_host/radius.cpp` | 12 394 B / `0EF3BB2B99F536484B11AAAA63611DA5` | 14 769 B / `CA77761E41F2CF2DCE99A7AAB8D5815F` | +28 行（workspace 取值块） |

4 文件合计 **152 642 B**（门限 390 KB = 399 360 B）；**CRLF = 0、裸 CR = 0**（二进制拷贝 + UTF-8 写入，已逐文件数过）。

**CORE 段逐字节相同（本包输出等价性的本地强证据）**：

- 基线 `[CORE-BEGIN]..[CORE-END]` = 116 797 B，md5 `02CCEE43F33FF54CA127CA3EA1BA97DF`
- 本包同一区段 = 116 797 B，md5 `02CCEE43F33FF54CA127CA3EA1BA97DF` ⇒ **逐字节相同**
- 只有 CORE 段**之后**的尾巴从 13 352 B 涨到 15 036 B（+1 684 B = 入口那 17 行）
  校验脚本：`python -X utf8 -B build\_v1690_equiv.py`

---

## 2. 唯一变量（三处，逐处给文件:行）

### (a) `op_host/radius.cpp:173-182`（基线此处是 L154–156 的 `currentWorkspace[0] = 0;`）

```cpp
size_t wsProbeBytes = 0;
if (!wide_axis && (dtype_x == ge::DT_FLOAT16)) {
    wsProbeBytes = (d >= 3) ? (static_cast<size_t>(4) * 1024 * 1024)
                            : (static_cast<size_t>(256) * 1024);
}
size_t *currentWorkspace = context->GetWorkspaceSizes(1);
currentWorkspace[0] = wsProbeBytes;               // ← L180，本包真正的"申请"
tiling->wsProbe = (wsProbeBytes > 0) ? 1u : 0u;   // ← L182
```

改动前后对照：基线是 `currentWorkspace[0] = 0;`（一个常数），本包是**逐 shape 计算出来的三个值之一**（0 / 4 194 304 / 262 144）。
`GetWorkspaceSizes(1)` 的调用点、`size_t*` 类型、返回值处理全部不变。

### (b) `op_kernel/radius.cpp:2197-2213`（插在 L2196 `GET_TILING_DATA_WITH_STRUCT` 之后）

```cpp
if (tiling_data.wsProbe != 0u) {
    reinterpret_cast<__gm__ uint8_t *>(workspace)[0] = static_cast<uint8_t>(1u);
}
```

基线在这里什么都没写（`(void)workspace;` 在 L2194，本包**保留**它）。新增只做一件事：
**每核写 1 个字节、写常量 1、偏移 0、不读回、不参与任何判断**。

### (c) `op_kernel/radius_tiling.h:28-30`（末尾追加）

```cpp
uint32_t wsProbe;
```

**为什么必须走 tiling 而不是 `workspace != nullptr`**：ws[0] = 0 的格子**根本不碰** workspace 是先决条件
（六格里任何一格越界写都会把对照格打坏），而"0 字节时框架给的指针是不是 nullptr"没有任何文档保证。
用 host 算好的 0/1 位来门控，是唯一不依赖框架空指针语义的写法。

---

## 3. 逐格 workspace 取值（判据全部来自 shape，host `op_host/radius.cpp:148` + `:174-177`）

判据 = **`wide_axis`**（基线 L148：`(n >= 8192) || ((m > 0) && (m*k >= 65536))`）再按 dtype / `d` 分档。
选它有两个独立理由：① 它**就是** baseline 自己在用的"ms 格 vs µs 格"分界，不是为本炮新造的阈值；
② 它的两个阈值都离端点极远（c1 的 `m*k = 2400` vs 阈值 65 536，差 27 倍）。

| 用例 | fp16 | D=3 | K≥64 | 单批 | n≥8192 | m·k≥65536 | `wide_axis` | **ws 字节** |
|---|---|---|---|---|---|---|---|---|
| c1 | 0 | 1 | 0 | 1 | 0 | 0（2 400） | false | **0**（fp32 ⇒ 落不进 fp16 分支） |
| c2 | 0 | 0 | 0 | 0 | 0 | 0（640） | false | **0**（同上） |
| c3 | 1 | 0 | 1 | 1 | **1** | 1 | **true** | **0**（wide ⇒ 被第一道门挡掉） |
| c4 | 0 | 0 | 1 | 1 | **1** | 1 | **true** | **0** |
| c5 | 1 | 1 | 1 | 1 | **1** | 1 | **true** | **0**（形状与 c7 同 dtype 同 D，**只靠 `wide_axis` 区分**） |
| c6 | 0 | 0 | 0 | 1 | 0 | **1**（≈688 000） | **true** | **0** |
| c7 | 1 | 1 | 0 | 1 | 0 | 0（2 400） | false | **4 194 304**（fp16 ∧ `d≥3`） |
| c8 | 1 | 0 | 0 | 0 | 0 | 0（640） | false | **262 144**（fp16 ∧ `d==2`） |

- **实测口径的落脚点**：`currentWorkspace[0]` 被写进 **`op_host/radius.cpp:180`**；逐 shape 的分档在 **L173–177**；判据 `wide_axis` 在 **L148**。
- **⚠️ 这是形状推断，不是平台回的用例号**：8 个用例的 fp16/D/K/单批 表来自 `AGENTS.md` §0.3 的第 131 炮普查，
  `n` 的分箱来自 `v534-nruler`（sid `6b0246f185ad43bbe07cb710`）。普查若错，就会是**别的格**拿到这个大小
  ⇒ 反证判据见 §6 第 1 条（ms 四格挪动 > 2% 即判据错位）。

---

## 4. workspace 指针是怎么拿到的（原文引用，不转述）

**本版 kernel 的实参传递**（`op_kernel/radius.cpp:2185-2187`，逐字）：

```cpp
template <typename DT_X>
__global__ __aicore__ void radius(GM_ADDR x, GM_ADDR y, GM_ADDR ptr_x, GM_ADDR ptr_y, GM_ADDR out,
                                 GM_ADDR workspace, GM_ADDR tiling) {
```

即 **workspace 是入口的第 6 个形参**，由框架按 host 声明的 `GetWorkspaceSizes(1)[0]` 分配后传入。
基线在此处直接丢弃它（`:2194 (void)workspace;`）。本包用的是**这个裸形参**（`:2212`）。

**为什么不用 `GetUserWorkspace(workspace)`**——同平台他队真实提交物里的规范写法是：

```text
refs/others/1_submission_1060506pinv/code/op_kernel/linalg_pinv.cpp:194
    GM_ADDR work=GetUserWorkspace(workspace);
refs/others/1_submission_1060506pinv/code/op_host/linalg_pinv.cpp:43-44
    auto ws=context->GetWorkspaceSizes(1);
    ws[0]=platform.GetLibApiWorkSpaceSize()+pinv::RectWorkspaceFloats(batch,t->rows,t->cols)*sizeof(float);
```

注意这两行是**成对**的：host 把 `GetLibApiWorkSpaceSize()` **加进** `ws[0]`，kernel 再从 `workspace` 上**跳过**这一段。
本仓 `D:/cann2026/tools/hostsim/kernel_operator.h:266-268`（我们自己的 CPU stub，**不是真机**）给出的同义实现是
`SysWorkspaceSlot() + EIGH_SYS_WORKSPACE_BYTES` —— 语义同样是**加一个保留偏移**。

⇒ 两种选择的风险不对称，而本包要的是「申请多大就量多大」：

| 写法 | 若该版本无保留偏移 | 若该版本有保留偏移 R |
|---|---|---|
| 裸 `workspace` + `ws[0] = 用户字节`（**本包**） | 正好落在自己的 buffer 头 | 落在申请区头部 ≤ 48 B（R 存在时那里是系统区，仍在**分配区内**，不越界） |
| `GetUserWorkspace` + `ws[0] = 用户字节` | 等价 | 指针 = base + R ⇒ **落到 4 MB 申请区之外 ⇒ 越界** |
| `GetUserWorkspace` + `ws[0] = R + 用户字节` | 多申请 R 字节 | 正确，但**被测量里混进了未知常量 R** |

⇒ 本包取第一行：**任何实现下写点都在分配区内**，且申请量就是标签上写的那个数。
不调 `GetUserWorkspace`、也不加 `GetLibApiWorkSpaceSize()`，是**为了测量干净**，不是因为它不可用。

---

## 5. 为什么这不是已封方向

1. **「发射侧杠杆已全部测完」不覆盖这一条**：`AGENTS.md` §0.5 第 2 条关的是 `blockDim` / kernel type / 空 Cube 核头开销，
   没有一条测过 **workspace 大小**。
2. **那五发 workspace 全 RE 的证据不适用于本包**：`build/research/qbox/DMA_BLOCKED.md:21-25`
   （`v453_s0b` / `v454_s0c` / `v459_off0` / `v455_s0e` / `v457_dump`）**全在 AIC 半侧**，
   而 `build/research/itable/s3-host.md:150-152` 自己把"AIV 半侧从未被同形探测过"写成**唯一残留格**，并给了复活测试。
   更重要：`2_roxy/REPORT_H1.md:17` 记着 devlab **驱动正常预建计时传 `nullptr, 0`**
   ⇒ 那五发拿到的 `workspace` 根本不是申请出来的 buffer（`v457_dump` 读回 `20616952414208`、把 wsSize 从 1 MiB 改到 2 MiB
   指针一个 bit 不变，正是铁证）⇒ **那是测量台的产物，不是平台的行为**。
3. **非零 workspace 本身不会让提交被拒**：同平台他队真实提交物 `refs/others/1_submission_1060506pinv` 就是
   `ws[0] = GetLibApiWorkSpaceSize() + …`（远大于 4 MB）+ kernel `GetUserWorkspace`，8/8 Pass。
   `AGENTS.md` §4 (c) 也记着「纯 vec 算子强制 MIX 时 workspace 不能为 0」这条**没有写任何后果**。
4. **它不是"又一个参数扫描"**：这是在给一条**被误当成事实的禁令**（`+920~1020 µs`）取证，而那条禁令正挡着本项目最值钱的路径。

---

## 6. 预期（全部 `[UNVERIFIED]`）、预登记读法、预登记反证

### 6.1 两种假设各自的账（现算，`python -X utf8 -B build\_v1690_calc.py`，`tbest` 用 `ALLROADS.md` §0 那套）

| 格 | ws | 基线 µs | 假设 A（便宜，+3 µs） | 假设 B（`+920/1020 µs`） |
|---|---|---|---|---|
| c7 | 4 MB | 8.983 | 11.983 → **32.68 分** | 928.983 → **7.25 分** |
| c8 | 256 KB | 7.297 | 10.297 → **33.84 分** | 1027.297 → **6.99 分** |
| 均分 | | **33.595**（现算复现 v940） | **30.654**（−2.94） | **24.120**（**−9.48**） |

⚠️ 表里用现算分，**不抄** `ALLROADS.md` §0 的分数列：那一列（c1 40.3 / c7 40.0 / c8 44.6）与它的 `tbest` 列不自洽
（现算是 42.6 / 42.6 / 47.5）⇒ 报账一律"两端各算一遍分再相减"（`AGENTS.md` §0.7(b) 四步法）。

**最坏情形代价 = −9.48 均分，全部落在 c7/c8 两格；ms 四格不在风险面内。**

### 6.2 主读法（同窗口差分 ⇒ 窗口项自动消掉）

`v940` 的同形状自然差（shape 只差 dtype）：**`c7 − c1 = +0.133 µs`**、**`c8 − c2 = +0.057 µs`**。

```
cost(4 MB)   ≈ (c7' − c1') − 0.133 = Δ₄
cost(256 KB) ≈ (c8' − c2') − 0.057 = Δ₂
每 MB 边际   ≈ (Δ₄ − Δ₂) / 3.75
```

- 为什么**不**用 ms 四格当窗口标尺：它们是 585/267/386 µs 级，1% 的窗口漂移就有 3–6 µs，
  **比要找的信号还大**。它们只用来做反证（§6.3 第 1 条），不用来标定。
- 四个 µs 格在 `v940` 里 `spin = min(24, m>>9) = 0`（m ≤ 75）⇒ 它们的基线里**没有计时尺子**，
  Δ 里只会有 workspace 的价 + 本包那 1 次标量 GM 存（≈73 cycle/核 ≈ 0.04 µs）。

### 6.3 预登记判据（**先写死，读数回来只许对照**）

1. **`Δ₄ ≤ 10 µs`** ⇒ **3.3 MB 的 CSR 桶表可建**，c4 的空间索引路径复活（本项目唯一的 6.85×/9.93× 路径）。
2. **`10 µs < Δ₄ < 100 µs`** ⇒ 边际方案：只有 c6 那档（1.4 MB，≈⅓ 价）还值得做；c4 档放弃。
3. **`Δ₄ ≥ 100 µs`** ⇒ 空间索引线**永久关闭**（`c4` 的 3.3 MB 无论如何都摊不掉），
   且 `AGENTS.md` §3 ② 的 `+920~1020 µs` 从"未测断言"升格为"有读数支撑"。
4. **线性度**：若 `Δ₄ / Δ₂ ≈ 16`（= 4 MB / 0.25 MB）⇒ 按大小线性计费，可用 `每 MB` 外推；
   若 `Δ₄ ≈ Δ₂` ⇒ 是"非零即罚"的**开关**代价，与外推无关 ⇒ 任何大小的 workspace 都只能接受同一个固定税。

### 6.4 预登记反证（读数回来若命中，本包**作废**，不许挑着解释）

1. **ms 四格任一挪动 > 2%**（c3 > 71.1 / c4 > 596.7 / c5 > 272.0 / c6 > 393.5 µs）⇒ 逐格分配判据错位 ⇒ **整张表作废**。
2. **c1 与 c2 同时挪动超过重复性**（`AGENTS.md` §0.6 实测重复性 c1 ±0.05 / c2 ±0.18 µs）⇒ 窗口坏了 ⇒
   只保留"`Δ₄ − Δ₂`"这一条差分结论（它不含窗口项），绝对值全部不采信。
3. **任一格 WA / RE** ⇒ 本包**不产生任何 workspace 价格数据点**；但那时结论变成
   "非零 workspace 在本平台 AIV 半侧不可用"，比现在（未测）更强，仍记录：
   若 RE，`_read_compile_msg.py` 读 `result[i].msg`，并把 `wsProbe` 逐格值一起归档。
4. **c7/c8 输出 WA 但其余 6 格正常** ⇒ 说明那 1 字节写确实越界/撞了别人的内存 ⇒ 立刻关闭这条线（不再试 `GetUserWorkspace` 变体）。

---

## 7. 门禁实数（全部本机跑过）

| 门 | 命令 | 结果 |
|---|---|---|
| 语义套件 | `python -X utf8 -B build\_suite_vec.py v1690-wsprobe` | **PASS，29/29**（0 个用例不一致，A/B 两列逐字节相同） |
| 判题拓扑 | `python -X utf8 -B build\v1032_pc.py v1690-wsprobe 40` | **PASS，8/8**（bn=40，A/B 逐字节相同） |
| 静态体检 | `python -X utf8 -B build\_prefire_check.py ops\radius\v1690-wsprobe` | **PASS，0 err / 0 warn** |
| 静态体检(差分) | `python -X utf8 -B build\_prefire_check.py ops\radius\v1690-wsprobe --parent=ops\radius\v940-c2vec` | **PASS（可发），0 err / 0 warn**，`差分：新增/改动 17 行` |
| CORE 段等价 | `python -X utf8 -B build\_v1690_equiv.py` | CORE 116 797 B / md5 `02CCEE43…` **与基线相同** |

### 7.1 ⚠️ 必须自己说清楚的三个盲点

1. **两道门只编 `[CORE-BEGIN]..[CORE-END]`**（`ab.SIM.extract_core(KERNEL)`）：本包新增的 17 行在 **L2197+，完全在门禁覆盖之外**
   ⇒ 29/29 与 8/8 只证明"**CORE 段没动**"，**不证明那 17 行能编译**。这是 `AGENTS.md` §4(d) 那类盲点的另一面：**门禁看不见入口**。
2. **host 那段从来没被任何编译器看过**（本机无 CANN/无 NPU，`_devlab.py ping` 恒坏）⇒
   `dtype_x` / `d >= 3` / `static_cast<size_t>(4) * 1024 * 1024` 这三处是按基线既有写法逐字对齐的
   （`dtype_x` 见 host L42–44，`d` 见 L34，`size_t` 见原 L155），但没有编译证据。
3. **`tiling_key_radius.h` 零校验**（`ASCENDC_TPL_ARGS_SEL` 是变参宏）—— 本包**没动它**，字节与基线相同，所以这条不构成风险。

---

## 8. 机制执行计数（诚实报：本地 **0** 次）

- 本包新增分支在**本地 29 + 8 = 37 条用例里被编译 0 次、执行 0 次**（原因见 §7.1 第 1 条：分支在 CORE 段之外）。
- **平台上的预期执行次数**：`wsProbe != 0` 只在 c7/c8 成立，而这两格 `wide_axis = false ⇒ blockDim = 20`
  ⇒ **c7 20 次 + c8 20 次 = 40 次标量 GM 存**（每核 1 次，同一地址同一值）；其余六格 **0 次**。
- `wsProbe` 在 kernel 里只有 **1 处**引用（`radius.cpp:2211` 的 `if`），在 host 里 5 处（含注释）⇒ 不存在"第二个开关"。
- 这 40 次写**不进任何计算路径**：`wsProbe` 不参与 `RadiusRunRange` 的任何路由判断，写进去的字节没有读者
  ⇒ 输出等价性由"CORE 段逐字节相同 + 唯一新代码只写 workspace"这两条共同保证。

---

## 9. 两条台账/任务书事实的更正（都是我自己核过的）

1. **`ops/radius/v1615-ws4k` 不是"只有 NOTES.md 的空壳"**：它 **4 文件齐**，`op_host/radius.cpp:159` 就是
   `currentWorkspace[0] = 4096;`（host 比基线大 302 B），kernel 与 `v940` **逐字节相同**（`3FDCDA81…`）。
   但它**没有本炮专属 NOTES**——`v1615-ws4k/NOTES.md` 与 `v940-c2vec/NOTES.md` **md5 完全相同**（`ABED69C677A10FD6AEC0D6F9B8B18A17`），
   既无 `v1615` 记录也无 sid ⇒ **台账里"测到 ~1 µs"没有依据，那个包从未发过**。
   （它对本题的价值：证明"改 workspace 不需要动 kernel"这条路早被想到过，只是没走完。）
2. **`AGENTS.md` §3 ② 的 `+920~1020 µs` 至今没有任何读数支撑**：本仓唯一出处是 `op_host/radius.cpp:5` 的一句**注释**，
   不是测量；而注释指向的 `v1615-ws4k` 是未发包（上一条）。
   ⇒ 正确表述是"**未测**"，不是"已测为 920~1020"。

---

## 10. 残留风险（写给自己，也写给读读数的人）

1. **代价**：若假设 B 成立，本包自损 **−9.48 均分**（§6.1）。这是买这条信息的价格，且只落在 c7/c8。
2. **框架语义**：若平台在 `ws[0] > 0` 时仍传 `nullptr`（不合理但本机无法排除）⇒ c7/c8 可能 RE。
   缓解：写点只在 `wsProbe != 0` 时执行，`ws[0] = 0` 的六格**根本不解引用**。
3. **保留偏移**：若该版本 `workspace` 前确有系统保留区且**真被框架使用**，那 1 字节可能撞上它。
   缓解：本内核不调任何高层库 API（无 matmul/kfc）、无 `SyncAll`/`CrossCore*`、无跨核通信
   ⇒ 框架在本算子身上没有要维护的系统态；且写点只有 1 字节、偏移 0。
4. **`ws[0]` 是否计入 aclnn 侧 `GetWorkspaceSize`**：不知道（`AGENTS.md` §3 ② 的原意可能就是指这一层）。
   本包量的正是**整条链上 workspace 大小的价格**，不区分是哪一层的成本 ⇒ 若是 aclnn 侧分配税，那对"能不能建 CSR 表"的结论**一样有效**。
