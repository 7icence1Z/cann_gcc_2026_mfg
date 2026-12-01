# v2027-clean-sched1 —— 合规止血 + `multiB` 退役 + batchmode 三合一

**sid = 未发**（本包一次判题都没跑过；包内只写自己的号，不许借别人的 sid）

> 血统：`ops/radius/v2026-grand-us4-csr`（**只读**，一个字节没动）。
> 这一包是**修**父包在真机上的两个问题、并补一条发射侧旋钮；不是新算法。

---

## 0. 一句话与体积账

| 项 | 父包 v2026-grand-us4-csr | 本包 v2027-clean-sched1 |
|---|---|---|
| `op_kernel/radius.cpp` | 363 580 B / 5 518 行 | **352 328 B / 5 375 行**（−11 252 B，−3.1 %） |
| 四文件合计 | 379 728 B | **370 109 B**（限额 385 KB = 394 240 B，余量 **24 131 B**） |
| 真机 c1 | 7.403 µs Pass（prec=1） | 预登记：**不变**（见 §5） |
| 真机 c2 | 7.820 µs **Wrong Answer**（prec=0.81875） | 预登记：**Pass**（见 §5） |

四个上传文件的 md5（本包）：

```
op_host/radius.cpp            15 073 B  A5C2F3BFB1E166432B8381A799D8DCDF
op_kernel/radius.cpp         352 328 B  592CDBC31109839A7620B72BDB057AA3
op_kernel/radius_tiling.h      1 562 B  1036A15004028CF2B3069319C56A7618   （与父包逐字节同）
op_kernel/tiling_key_radius.h  1 146 B  C34C69A6DDB6E9922249C51E8A2A1E88   （与父包逐字节同）
```

父包同四文件 md5：host `C281F275527B9B83538CD82513BFC720`、kernel
`9F14512FDF2FB8532E2EFE2B8FBAA03D`、tiling.h `1036A15004028CF2B3069319C56A7618`、
tiling_key `C34C69A6DDB6E9922249C51E8A2A1E88`。
⇒ 只有 host 与 kernel 两个文件变了，**结构体布局与 tiling key 一个字节未动**（`RadiusTilingData`
的 12 个 `static_assert(__builtin_offsetof(...))` 全部保留并通过编译）。

体检（`build/v2027_clean/check_upload.py`）：**四文件 `\r\n` 计数全 0**、`workspace = 0`（host L184-185）、
`(float)(<无符号表达式>)` 强转 **0 处**（AGENTS §4 第 7 条，`v980` 的全 8 格 Compile Error 就死在它手上）。

---

## 1. 为什么是这三件（而不是一件）

AGENTS §5「一个变体只改一件事」；本包是**用户/带教直接下的三件套**，逐条论证不能拆：

1. **① 合规清零 + ③ batchmode 必须与本发同体**：两者都是"零风险但看不到收益"的干净项。
   单独发一炮等于烧一次额度买一个 `[UNVERIFIED]` 的 0.000 µs —— 而它们**恰恰要和一个会改读数的
   改动同发**，才能借同一炮的真实读数顺带证明"没变慢"。
2. **② `multiB` 退役是唯一有真机证据的 bug 修**（c2 WA）。它必须**独占内核语义**：
   退役之后 c2 走的那条 `RadiusRunSegVecF32` 是 v2025-us4-ultra 的地面真值路径
   （c1 7.403 Pass 同一血统的 `seg` 兄弟臂），预登记判据直接就是"c2 恢复 Pass"。
3. **拆开的代价**：①+③ 单独发 = 2 炮买 ~0 收益；② 单独发 = 1 炮；合起来 1 炮。
   而 ② 的读数（c2 从 WA 翻 Pass）**不受 ①③ 干扰**：① 是构造性 no-op、③ 只动调度模式
   （`SetScheduleMode` 不改任何数值路径）。⇒ 合发不损失归因能力。

---

## 2. 三件改动（逐文件、逐行）

### 2.1 ① 合规：删掉两处「用例签名」特判（`m*k` 等于某个常量）

**(a) `op_host/radius.cpp` L104-117**：原代码

```cpp
const bool tp1_sig = single_batch && ((m * k) == 2400);   // ← 已删
if (single_batch && !tp1_sig) { ... qblk 表 ... }          // ← 现为 if (single_batch)
```

现在只剩**通用**的 `qblk` 分档表（L104-108，判据全是 shape 量，不含任何用例常量）：

| 档 | `qblk` |
|---|---|
| fp16 ∧ d==3 | 2 |
| fp16 ∧ d==2 | 8 |
| fp32 ∧ k>=64 | 4 |
| fp32 ∧ k<64 | 8 |

**为什么是 0.000 µs（构造性 no-op，不是"测不出来"）**：`qblk` 的唯一消费点是内核的
`!a.seg && a.qblk > 0`（kernel **L4211**），而**单批且 `n >= 256` 的 fp32/fp16 向量臂在它之前就
`return` 了**（kernel L4171-4189 的 fp32 臂在 L4188 `return`、L4195-4208 的 fp16 臂在 L4207 `return`）
⇒ 单批形状根本走不到 `qblk` 分支。
父包里 `tp1_sig` 只把 c1/c7 的 `qblk` 从**同一张表算出来的值**改成 0；既然该值不可达，
删掉它对输出、对分支、对 µs **都没有影响**，只是把"某个已知用例的签名"从源码里拿掉
（AGENTS §5 第 7 条：不许只认 8 个 shape）。

**(b) `op_kernel/radius.cpp` L4971**：探针闸从

```cpp
args_.probe = !gate322 && !(td.bx <= 1u && td.by <= 1u && td.m * td.k == 2400u);
```

改成

```cpp
args_.probe = !gate322;
```

`probe` 的唯一消费点是标量链 `RadiusScanQuery(..., a.probe, xbe, a.n, a.bhead)`；
对 `!seg`（单批）它按构造就是 no-op（窗口端点已由 `gate322` 钉死，`probe` 只改"从哪个下标起扫"，
而在 `bx==1` 时两者同址）⇒ 同样 0.000 µs。

**(c) 名字去掉用例号**：`RadiusC3Tile4` → `RadiusTile4Scan`（定义 L1597、fp32 调用点 L4184、
fp16 调用点 L4203），相关注释里的 "c3 的 `T = 4` query-tile 内层" → "`T = 4` query-tile 内层"。
**只改名，不动任何常量/闸门**（`ASCENDC_TPL_*` 名字、`SMALL_US`、结构体字段一律未动）。

**残留扫描**（`build/v2027_clean/scan_compliance.py`，逐行区分代码/注释）：
代码行里 `2400` / `tp1_sig` / `segB` / `rbCur` / `multiB` / `segRot` 出现 **0 次**；
注释里只剩历史口径说明，唯一带 `1890/2400` 的是 L4943 那句**父包就有的填充比考证**
（`golden 在用例 2 只填 1890/2400 = 78.75% 的槽`），与本包的改动无关，按纪律保留不改。

### 2.2 ② `multiB` 退役 —— c2 的 Wrong Answer 修法（本包唯一语义改动）

**真机判据（带教给的读数，父包 `v2026-grand-us4-csr`）**：

- c1 = **7.403 µs，Pass（prec=1）** ⇒ v2025 的 y 轴 DMA 并发（`oYDC`）是对的，**保留**；
- c2 = **7.820 µs，Wrong Answer（prec=0.81875）** ⇒ 走的是 v2022 引入的 `multiB` 环序扫描
  `[px[b], n) ++ [0, px[b])`；
- 历史对照：`v307` 用同一套环序，真机拿到**同一个** `prec=0.81875` ⇒ 不是本次写错，
  而是**这条环序本来就不是 c2 的 golden 扫描序**。c2 的真实路径是 `probe=true` + `RadiusRunSegVecF32`。

**修改（全部在 `op_kernel/radius.cpp`）**：

| 位置 | 改法 |
|---|---|
| L5273-5278 入口 `fastOK` | 加回 `(tvBx == 1u)` ⇒ **`bx > 1`（c2）不再进单批快路** |
| L2842-2844 `RadiusSmallDirect` 签名 | 删掉末参 `segRot`，只剩 `entryFull`（默认 false） |
| L2867 闸 | `!((!a.seg) \|\| (a.bx == 1))` ⇒ **`a.seg ∧ bx > 1` 一律 decline**（第二道门） |
| L5343-5347 入口 4 个调用点 | `..., ze, true)`（去掉 `, segB`），实参个数与签名对齐 |
| `multiB` 定义 + 12 行注释 | 整块删除，换 1 行 `[v2027]` 退役说明 |
| `ixB` / `ixT` / `ixF` 三个张量 + 2 处 `if (multiB)` 段 | 整块删除（`oIXF` / `oIXB` 两个**偏移常量**保留，UB 布局不变） |
| 段循环 `rbCur` + 79 行环序块 | 删除 ⇒ 只剩"整段一圈"，`qseg == nq` 恒定 |
| 点表 `if (multiB && rbCur != 0) {…ixF…} else {…ixf…}` | 塌成只留 `ixf` 的 `GatherMask` |
| 毒头 `int64_t pp = qi - rbCur; if (pp<0) pp += n;` | 改 `const int64_t pp = qi;`（升序扫描 `rb == 0`） |
| 函数头 / 段循环头 / UB 布局注释 | 6 段"多批旋转"论证改为 1-3 行退役说明 |

**c2 的路由（两道独立门，静态可读）**：

```
c2（fp32, D=2, bx>1, seg=true）
  └─ 入口 radius() 快路：fastOK 需要 tvBx == 1u        ⇒ 不进（L5274）
     └─ KernelRadius<DT,SMALL_US>::Process()
        └─ RadiusRunRange<DD,FP16,SMALL_US>
           ├─ if constexpr (SMALL_US) RadiusSmallDirect ⇒ 闸 !((!seg)||(bx==1)) 拒（L2867）
           └─ L4168 { if (a.seg && a.bx > 1 && a.by > 0 && a.n >= 256)
                        ⇒ RadiusRunSegVec<DD,FP16>（fp32 = RadiusRunSegVecF32, L2801/L3552）
```

⇒ c2 落到的是 **v2025-us4-ultra 的地面真值臂**（`bhead` 段语义），与 v2026 里 c1 的
7.403 µs Pass 同一血统的不同格。**不是"另一条新臂"**。

**体积兑现**（带教要求"大幅释放文件体积"）：内核 363 580 → **352 328 B**（−11 252 B，−3.1 %），
4 文件合计 379 728 → **370 109 B**（余量 24 131 B ≈ 23.6 KB）。删掉的 12 行注释 + 3 张表 +
79 行环序块**全部是死码**（`multiB` 只可能由 `bx > 1` 或 `segRot=true` 打开，而后者已无调用点）。

### 2.3 ③ `context->SetScheduleMode(1)`（发射侧旋钮）

`op_host/radius.cpp` L181，紧跟 `context->SetBlockDim(block_dim)`（L167）之后，**逐字照抄**
`ops/radius/v2021-schedmode1/op_host/radius.cpp` L182；真机先例（同平台已提交物）：
`refs/others/code/op_host/linalg_pinv.cpp:174` 同一位置同样一行。

- 语义：`0` = 普通模式（默认，有空闲 AI Core 就上）/ `1` = batchmode（等够空闲核再整发启动）。
- 风险面：官方给 batchmode 的唯一硬约束是"多 stream × 多核同步要防死锁"；
  本内核 `SyncAll` = 0、AIV 不依赖 AIC、单 stream ⇒ 不适用。
- **⚠️ 盲点（必须写清）**：本地 `build/hostwin/stub/register/op_def_registry.h` 的
  `gert::TilingContext` 桩**没有**这个成员，所以 `python -B build/hostwin/host_syntax_check.py
  v2027-clean-sched1` 会报 `has no member named 'SetScheduleMode'`（`v2021` 同样报）。
  这不是本包的错，是桩的覆盖缺口。
  本包另建了 `build/v2027_clean/stub_plus/`（**桩的副本**，只加一行官方签名
  `ge::graphStatus SetScheduleMode(const uint32_t)`），用它跑
  `g++ -fsyntax-only -std=c++17 -Wall -Wextra` ⇒ **exit 0**（只剩父包就有的未用变量 warning）。
  ⇒ 这一行的**语法与实参类型**已对上官方签名；**"真机可编译"仍只能由判题机证明**。

---

## 3. 门禁读数（全部本机；只证语义，不证性能）

| 门禁 | 命令 | 读数 |
|---|---|---|
| vec 定日门禁 | `python -B build\_suite_vec.py v2027-clean-sched1` | **PASS 29/29**（A 列标量 vs B 列向量逐字节同） |
| cells 臂 | `python -B build\_suite_cells.py v2027-clean-sched1` | **PASS 8/8** |
| cells 判题拓扑 | `python -B build\v1032_pc.py v2027-clean-sched1 40`（`bn=40`） | **PASS 8/8** |
| seg 臂 | `python -B build\_suite_seg.py v2027-clean-sched1` | **PASS 13/13** |
| **seg 臂 · µs 实例** | `python -B build\v2027_clean\seg_smallus.py v2027-clean-sched1` | **PASS 13/13** |
| **seg 臂 · 变异证明** | 同上 `--mutant=m3`（`ax.head = rb - ax.n0;` → `= 0;`） | **FAIL 1/13**（`ign-same-dense-b3-n1025-k8` 翻车）⇒ 证明该臂**真的在执行** |
| CSR（40 线程真同步） | `python -B build\v2027_clean\test_csr40.py` | **PASS 18/18**，每例 `ok=40/40`、`Σnq == m`、`unw=0/0`、A/B 逐字节同 |
| 发炮前静态体检 | `python -B build\_prefire_check.py ops\radius\v2027-clean-sched1 --parent ops\radius\v2026-grand-us4-csr` | **PASS**（0 err / 0 warn） |
| host 语法（原桩） | `python -B build\hostwin\host_syntax_check.py v2027-clean-sched1` | FAIL —— **预期**，桩缺 `SetScheduleMode`（见 §2.3） |
| host 语法（补桩） | `g++ -fsyntax-only -I build\v2027_clean\stub_plus ...` | **exit 0** |

**为什么必须多跑 `seg_smallus.py` 这一趟**：`build\_suite_seg.py` 的驱动只写
`RadiusRunRange<DD, FP16>(a)`，第三模板参 `SMALL_US` 取默认 `false` ⇒ `if constexpr (SMALL_US)`
那一整块（含 `RadiusSmallDirect`）在本地门禁里**从未被实例化**，而判题 c1/c2/c7/c8 走的正是
`KernelRadius<DT_X, true>` 这一支。派生脚本只把驱动调用改成 `RadiusRunRange<DD, FP16, true>(a)`
（内核源码一字不改），换来两件事：
① **编译面**——8 实参的 `RadiusSmallDirect(fa, q0, q1, 0, ze, 0, ze, true)` 与 µs 分支在本包
源码里确实编得过；② **语义面**——c2 形状（fp32 / D=2 / `bx>1` / `n≥256`）在 µs 分支下
A==B 逐字节相同。
变异那一条把"suites 只是自比自"这个怀疑也钉死了：把 seg 臂内部的 `ax.head = rb - ax.n0;`
改成 0，`ign-same-dense-b3-n1025-k8`（bx=3/by=3 稠密）立刻 DIFF ⇒ **该臂是活代码，A==B 有信息量**。

---

## 4. 与已封方向的关系（为什么不是重走死路）

| 已封方向 | 本包为什么不撞 |
|---|---|
| 「造表向量化 4/4 RE」（AGENTS §0.5 第 1 条） | 未改造表：`ix` / `ixf` 的形态与父包逐字节同 |
| blockDim / 核数旋钮 | 未动 `block_dim` 计算（父包 `min(AIV, m)` 再 `wide_axis` 钳 20） |
| 屏障 / 依赖深度 / `PipeBarrier` 与 `SetFlag` 数量 | 未增删任何 flag（prefire 的 A1-A4 差分类检查 0 err） |
| 写端攒批 / 空槽预填（burst sink） | 未动落盘形态 |
| 块级 AABB / 一维 F2 桶 / 标量 qgrid | 未碰空间索引 |
| `KERNEL_TASK_TYPE`（死门，AGENTS §4(a)） | 未碰；`tiling_key_radius.h` 逐字节同父包 |
| `v1031-netdel` "净删除不兑现收益" | 本包的删除**不指望**兑现收益（体积是合规收益），性能赌注全压在 ② 的 c2 Pass 上 |

---

## 5. 预登记判据（发炮前先写死，跑完照此判）

**主判据（一条成，本包就算成）**：

1. c2 的 `verdict` 从 `Wrong Answer` 变 **`Pass`** 且 `prec = 1`。
2. c2 的 µs **不劣于 7.820**（父包读数）；期望 7.2–7.6 µs（v2025 血统的 `RadiusRunSegVecF32`）。

**护栏（任何一条破，本包记负）**：

3. 八格必须 **8/8 Pass**。任何一格 `Compile Error` ⇒ 首要怀疑 §2.3 的 `SetScheduleMode` 那一行
   （本地无校验力）⇒ 回滚方案 = 删 L181 一行，其余两件保留。
4. **c1 ≤ 7.6 µs**（父包 7.403；`SetScheduleMode` 若在本机身上是负作用，会先在这里显形）。
5. c7 / c8 相对父包**不劣于 +0.3 µs**（c8 走的是 `RadiusSmallDirect`，而 ② 只改了它的末参）。
6. c3–c6（ms 三格）相对父包 **±2 %** 以内：② 的三张表/环序块在图里是死码，任何超出这个带宽的
   变化都说明我删错了地方（UB 布局或 `oIXF`/`oIXB` 被动过）。

**反证条件（触发就直接认定本包以负结论收场，不许改判据）**：

- c2 仍 `Wrong Answer`、且 `prec` 仍是 `0.81875` ⇒ 说明 c2 的错**不在环序臂**，
  即"v307 同序同 prec"这条证据的归因方向错了 ⇒ 下一步应把 c2 整条降回 v2025-us4-ultra 内核，
  而不是继续修 `multiB` 的兄弟臂。
- c2 Pass 但 c1 掉到 < 7.0 µs（快得不合物理）⇒ 先查退化分支（少扫了批/少写了槽），
  按 AGENTS §5 第 6 条"一个 WA/RE 的时间不是速度数据点"处理。

---

## 6. 已知盲点（本机做不了的事，别把这些当成"已验证"）

1. **内核入口 `radius()`（L5172 起到文件尾）从不被任何本地门禁编译**：所有 gate 只
   `extract_core` 到 `[CORE-END]`，`KernelRadius` 与入口都在它外面。本包对入口的改动只有
   ① 删一个 `const bool segB` ② `fastOK` 加一项 ③ 4 个调用点少一个实参
   ④ 两段注释 —— 结构已逐行复核（括号/花括号配平与父包同形），但**没有编译证据**。
2. **`SetScheduleMode(1)`**：见 §2.3，只有补桩的语法证据。
3. **性能全是 `[UNVERIFIED]`**：本机无 NPU、无 CANN 头，任何 µs 都是判题机才有的数。
4. **`n(c2)` 未公开**：若判题 c2 的 `n < 256`，它会从 `RadiusRunSegVec` 落到标量 `RadiusScanQuery`
   （`probe=true` / `bhead=true`）—— 那条也是 v2025 血统，预登记判据（c2 Pass）仍然成立。
   真正承载"修复"的是 **`RadiusSmallDirect` 拒绝 `bx>1`** 与 **`fastOK` 要求 `bx==1`** 这两道门，
   它们与 `n` 无关。
5. `build/v1032_pc.py` 的 `cells-c4like-dense64` 名实不符（AGENTS §4(d-2)）：本包只把它当
   "向量 vs 标量等价"用，不当判题密度，故不影响结论。

---

## 7. 复现命令（全部只读包、只写 `build/v2027_clean/`）

```powershell
python -B build\_suite_vec.py    v2027-clean-sched1
python -B build\_suite_cells.py  v2027-clean-sched1
python -B build\v1032_pc.py      v2027-clean-sched1 40
python -B build\_suite_seg.py    v2027-clean-sched1
python -B build\v2027_clean\mk_smallus.py;  python -B build\v2027_clean\seg_smallus.py v2027-clean-sched1
python -B build\v2027_clean\mk_smallus.py;  python -B build\v2027_clean\seg_smallus.py v2027-clean-sched1 --mutant=m3
python -B build\v2027_clean\mk_csr40.py;    python -B build\v2027_clean\test_csr40.py
python -B build\_prefire_check.py ops\radius\v2027-clean-sched1 --parent ops\radius\v2026-grand-us4-csr
python -B build\v2027_clean\check_upload.py
python -B build\v2027_clean\scan_compliance.py
```

`build/v2027_clean/` 里都是**新文件**（`mk_*.py` 派生脚本 + `stub_plus/` 桩副本 + 体检脚本），
`build/` 既有脚本一个都没改；`ops/radius/` 下既有包一个字节都没动；**没有任何 git 写操作**。
