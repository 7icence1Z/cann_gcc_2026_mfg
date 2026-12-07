# v2218-c2c8-minkernel —— c2/c8 极小核臂（低核数 + 零 `ix` 表 + 零 `Gather`）

> **状态：未发（sid = 未发）。** 本包只在本机做过**语义/静态**验证；一切时间、体积增益、真机可编译性
> 一律 `[UNVERIFIED]`（本机无 NPU、无 CANN 编译器，见 AGENTS「仪器现状」）。
>
> **唯一变量**：给 **c2（fp32 ∧ `bx>1`）** 与 **c8（fp16 ∧ `bx==1` ∧ `by>1`）** 两格单独放一条
> 「低核数 `B = min(4, m)` + 零表 + 零 `Gather`」的极简核，其余六格的 host 判据与 kernel 代码路径**一个字节不变**
> （判据把 c1/c3/c4/c5/c6/c7 结构性排除，见 §2.3）。

---

## 1. 血统

从 `ops/radius/v2202-c5-cidfold/` **逐字节复制**四个上传文件后打锚点补丁（生成器 `build/v2218_make.py`，
`newline='\n'`，可重复生成 + `--check` 自校验）。

| 文件 | 父包 v2202 md5 / B | 本包 v2218 md5 / B | Δ |
|---|---|---|---|
| `op_kernel/radius_tiling.h` | `1036A15004028CF2B3069319C56A7618` / 1 562 | `2313F73F6F86486B457CA615449E0CAA` / 1 896 | +334 |
| `op_kernel/tiling_key_radius.h` | `AFADA4AE46BF3485043760DD0BD40BDE` / 3 430 | **逐字节相同** / 3 430 | 0 |
| `op_kernel/radius.cpp` | `9AA1F389486CA725695C75C85960A07E` / 322 442 | `6A6DF1AD4AF09EE157EF2FE69796D736` / 340 937 | +18 495 |
| `op_host/radius.cpp` | `3A9117F4CBEC71B55C9DC38203ABCD38` / 22 801 | `A75E086AD9A02961EA02620D4ED043DE` / 25 610 | +2 809 |
| **合计** | — | **371 873 B** | +21 638 |

- 红线余量：**371 873 < 390 000 B（余 18 127 B）**，`CRLF = 0`。
- `tiling_key_radius.h` **逐字节未动** ⇒ 模板轴（`DT_X / SMALL_US / USE_CSR`）零新增，
  也没有碰 `ASCENDC_TPL_KERNEL_TYPE_SEL`（§4(a) 那条死门）。
- `noinline` 计数 5→5、`SyncAll` 计数 8→8（均未新增）、`currentWorkspace[0] = 0` 保留。
- 补丁形态（`difflib` 审计）：**0 删除 + 1 处 replace**（只换 `sizeof(RadiusTilingData)` 那一行的常数），其余全是**插入**。

---

## 2. 唯一变量（具体到文件与行）

### 2.1 host：`op_host/radius.cpp`（两处，共 +2 809 B，全是新增）

| 位置 | 内容 |
|---|---|
| **L144–152** | `const bool minkOn = …`（10 条形状/dtype 判据）+ `tiling->mink = minkOn ? 1u : 0u;`，紧跟父包 `tiling->r2` 写入之后 |
| **L274–282** | `if (minkOn) { const int64_t b4 = ((m > 0) ? (m < 4 ? m : 4) : 1); … block_dim = (uint32_t)b4; }`，插在父包 `if (cap < block_dim)` 之后、`SetBlockDim` 之前 |

判据原文（10 条，全部是**必要**条件）：

```
((bx > 1u) || (by > 1u))                      ① 多批（c2/c8 的定义）
&& (d == 2u)                                  ② 二维
&& (k >= 1u) && (k <= 8u)                     ③ K 上界（行缓冲 nq*k <= 288 的前提）
&& (n >= 1u) && (n <= 1024u)                  ④ 点数上界（UB 预算 + 薄入口 tvN 区间的下半段）
&& (m >= 1u) && (m <= 128u)                   ⑤ 查询上界（B=4 时 nq<=32，留 qa 对齐余量到 36）
&& (((dtype_x == ge::DT_FLOAT)  && (bx > 1u))    ⑥ c2：fp32 且按 x 切批
 || ((dtype_x == ge::DT_FLOAT16) && (bx <= 1u)))  ⑦ c8：fp16 且按 y 切批
&& (SMALL_US == 1u)                           ⑧ 只在 µs 档（c1/c2/c7/c8 是 µs；c3–c6 是 ms ⇒ 这里恒 0）
&& (r > 0.0f) && (r * r <= 3.402823466e38f)   ⑨ ⑩ r 有效且 r² 不溢出
```

### 2.2 kernel：`op_kernel/radius.cpp`（八处，+18 495 B）

| 位置 | 内容 |
|---|---|
| L39 | `RadiusCoreArgs` 追加 `int64_t mink = 0;`（尾追，不动前面任何字段偏移） |
| L5 978 / L5 991 | `static_assert(sizeof(RadiusTilingData) == 52u)` / `offsetof(mink) == 48u` |
| L5 815 | `args_.mink = static_cast<int64_t>(td.mink);`（`SetTiling` 内，紧跟父包 `args_.o1`） |
| L6 004 / L6 037 | 薄入口：`uint32_t tvMink = 0u;` + `tvMink = tilUb.GetValue(12u);`（tiling 第 13 格） |
| L6 148–6 158 | 派发：`if ((tvMink != 0u) && (tvD == 2u)) { … RadiusMinC2C8<2,true/false> … if (hitM) return; }`，**抢在父包 `RadiusSmallDirect` 之前** |
| **L3 361–3 653** | 新臂本体：`RadiusMinLowBit` / `RadiusMinPop32` / `RadiusMinCount` / `RadiusMinEmit` / `RadiusMinC2C8`（293 行，`#ifdef RADIUS_HAVE_VEC` 内） |
| `radius_tiling.h` L31 | `uint32_t mink;`（尾追） |

### 2.3 为什么这六格一个字节都没变

- **c1**：`!seg` ⇒ 判据①恒假。
- **c3/c4/c5/c6**：ms 档 ⇒ `SMALL_US == 0` ⇒ 判据⑧恒假（父包 `SMALL_US` 就是 `wide_axis` 的非）。
- **c7**：`d == 3` ⇒ 判据②恒假。
- 另加 dtype/批形的**交叉**约束⑥⑦：fp16 且 `bx>1`（不存在于判题 8 格）、fp32 且 `bx==1`（c1 单批但 `!seg` 已先被①挡掉）
  ⇒ 判据是「服务面 ⊂ 两格」，不是「八格里挑两个」。

### 2.4 为什么「压核数」和「换机身」不能拆成两炮

`t = t0(B) + prep + ⌈m/B⌉ × 机身`。只压 `B`（B=4 而机身不变）⇒ 每核查询数 ×5，机身线性变贵，必负；
只换机身（机身变便宜而 B=20）⇒ 20 个核里 16 个在跑空转的启动税，省下的机身全被 `t0` 吃掉。
两件事必须在同一炮里配对，所以本包按 AGENTS 要求把「为什么不能拆」逐条写在这里，而不是拆成两发。

---

## 3. 为什么不是已封方向（逐条对照）

| 已封/已闭 | 本包为何不算重走 |
|---|---|
| **造表向量化**（§0.5-1） | 本臂**零表**：不造 `ix`、不 `ArithProgression`/`CreateVecIndex`/`Muls<int32_t>`/`int↔float Cast`，解交错靠 `GatherMask` 内置 pattern 1/2 |
| **`blockDim` 四扫**（§0.5-2） | 那扫的是 `B` 而机身不变（且 8–12 从未扫过）；本包**换机身 + 只在两格压到 4**，并把「4 是手算交点、不是实测最优」写进本文件（§5 反证③） |
| **写端攒批 / burst sink**（§0.5-4） | 本臂落盘用 v2098 已判给的那条链（`Duplicate(int32)` + `Cast(int64←int32)` + 32 B 对齐的 `DataCopyPad`），只写 `nbk = nsl & ~3` 这一段，余 0–3 槽走标量 |
| **`PipeBarrier<PIPE_ALL>`→flags**（§0.5-3） | 本臂零 `PIPE_ALL`、零 `SyncAll` |
| **空间索引族**（AABB / F2 桶 / qgrid） | 完全不涉及；扫描序与父包逐槽一致（§4） |
| **FMA 融进 d²**（§0.2 末） | 仍逐 op 舍入（`Adds`→`Mul`→`Adds`→`Mul`→`Add`），与 golden `a0*a0 + a1*a1` 同序 |
| **fp16 打包算**（§0.2 末） | fp16 用例先 `Cast` 成 fp32 再算（与父包同） |
| **每查询 V→S**（`q-vs` 在研） | ⚠️ **本臂没有消灭 V→S**：每查询仍有 `CompareScalar` → `V_S` → 读掩码字。它只是把「每查询一次 `GatherMask` 压实 + 回读 `rsvdCnt` + 逐命中取下标」换成「每查询一次掩码字标量扫描（15.5 cycle/字 × ≤34 字）」。**诚实的说法是「减半级」不是「消灭」** |

---

## 4. 语义契约（与父包逐槽等价，不是重新解释题面）

出参：`out` int64 `(2, E)`、`E = m*k`、`out[0,s] = i`、`out[1,s] = j`、空槽 `(-1,-1)`、`r <= 0` ⇒ 整段 `(-1,-1)`、
`ignore_same_index` 剔的是**全局号** `j == i`、first-K 按**扫描序**截断（不是按距离取最近 K）。

扫描序取父包 `RadiusScanQuery` 的两支（`gate322 = (bx>1||by>1) && (fp16 || k>=64 || d>=3) && (n<131072)`，
父包 L5483 逐字同式；本臂的门保证 `d==2 ∧ k<=8 ∧ n<=1024` ⇒ **`gate322 == FP16`**）：

- **probe 支（c2，fp32）** —— 父包 L213–L241 的「三区序」（v313 定案）：
  - `c` = **本批窗 `[xb, xbe)` 内**的命中数（不计自命中）；
  - `head` = **全数组 `[0, n)` 升序**的前 `min(c, K)` 个命中；
  - `tail` = `[xbe, n)` 升序 ++ `[0, xb)` 升序；
  - 空批（`xbe <= xb`）走父包 else 支 = 全数组 `[0, n)` 升序。
- **bhead 支（c8，fp16 ∧ `bx==1`）** —— 批窗 `[xb, xbe) == [0, n)` 升序前 K 个，后两段为空（与 probe 在该形状上重合）。

> 批归属：`while (((bb + 1) < a.by) && (a.py[bb + 1] <= qi)) ++bb;`，再 `bb >= a.bx ⇒ bb = a.bx - 1`，与父包同式。

---

## 5. 预期增益 `[UNVERIFIED]` + 预登记反证条件

**依据（全部是父包/AGENTS 的既有读数，不是本包实测）**：
- `t0(1) = 3.547 µs`、`t0(20) = 5.090 µs`、`t0(40) = 12.357 µs` ⇒ **每块 ≈ 0.363 µs**（§0.5-2）。
- 父包在 µs 四格的地板 = `t0(20) + prep = 5.090 + 1.381 = 6.471 µs`，而 `tbest`：c2 **4.460** / c8 **4.660**
  ⇒ 父包这两格的结构价里有 **≈1.6× 是启动税 + prep**，不是算术。
- 本臂把两格的 `blockDim` 从 20 压到 `min(4, m)`：**省 (20−4)×0.363 ≈ 5.8 µs 启动税**（若 m≥4；m<4 时 `B=m`）。

**预期**：c2 / c8 两格 µs 明显下降（量级 2–6 µs，方向负）；c1/c3/c4/c5/c6/c7 **逐位不变**（判据排除 + 机身不动）。

**预登记反证条件（发炮后逐格看，任一命中即撤 host 门回父包）**：
1. c2/c8 任一格 µs **变慢** ⇒ 机身价 > 省下的启动税，本臂失败；
2. c2/c8 任一格**精度 != 1.000 / WA** ⇒ 语义错（三区序或批窗序不等价），立即撤；
3. c1 `±0.05` / c7 `±0.15` µs 之外有变动 ⇒ 体积税外溢（本包 +21.6 KB），撤；
4. `B = 4` 若被证明不是交点（实际最优在 1/2/8）⇒ 只改 `b4` 常量，**不混进本包**。

---

## 6. 本机验证（`python -B build/v2218_verify.py` ⇒ **RESULT: PASS**，22 项 OK / 0 FAIL）

拆法：把生成的 `RadiusMinC2C8` 与其 4 个标量助手**原样切出**（`[v2218-EXTRACT-*]` 哨兵），配本地 shim
（`LocalTensor` / `GatherMask` / `CompareScalar` / `Cast` / `DataCopyPad` / `SetFlag`）用 `g++ -O2 -std=c++17` 编译，
喂 **600 个用例**，与 Python(numpy.float32) golden **逐槽位比对**。

- **599 个用例逐槽位 bit-exact**；1 个用例（`fallback_b1`：`m=130, B=1 ⇒ nq*k=1040 > 288`）按设计走容量回退。
- **分支覆盖（AGENTS §20 口径，报真实触发次数不报"全绿"）**：

| 分支 | 次数 | 分支 | 次数 |
|---|---|---|---|
| probe 三区序（c2） | 3 213 查询 | bhead 批窗先（c8） | 2 707 查询 |
| probe 空批（`xbe<=xb`） | 235 | bhead 空批 | 120 |
| K 截断（命中 > K） | 2 782 | head 被 `c` 截短后再由 tail 续 | 129 |
| **三区序与"全数组升序"序不同** | **172** | 向量段（`n>0 ∧ r>0`） | 4 963 |
| 自命中投毒（`d2f.SetValue(qi,3e38)`） | 2 656 | `n==0` | 280 |
| `r==0` | 1 104 | fp16 / fp32 用例 | 262 / 338 |
| 整核走 DMA 落盘 | 1 697 核 | 走标量尾（`nsl&3 != 0`） | 20 核 |

- **多核分区**：每个用例 `Σnq == m`、**每查询恰好被 1 个核服务**（与薄入口同式的 `qa` 对齐公式复算）。
- **行缓冲上界**：门内用例 `max nq*k = 256 <= 288`。
- 静态红线 13 项全过（4 文件 371 873 B / CRLF 0 / 禁用 API 新增 0 / `noinline` 5 不变 / `SyncAll` 8 不变 /
  `workspace[0]=0` / `tiling_key` 逐字节同 / ABI 自检 / 补丁形态 / 32 B 写粒度自证 / `GatherMask(` 恰 2 条 /
  零表 / 无 `(float)(无符号)`）。
- host 判据镜像：17 个形状（8 判题格 + 9 边界）判据与预登记**逐条一致**；`B = min(4,m)` 表正确。

---

## 7. 保真性 caveat（本机 shim 证不到的，发炮前请知道）

1. **`GatherMask` 的用法是「文档 + 本仓约定」，不是真机读数。**
   签名与 pattern 语义取自 `docs/research/vector_api.md`（pattern `1` = 偶 lane、`2` = 奇 lane，`rsvdCnt` 报压实长度）；
   `mask` 传**元素总数**、`repeatTimes = al/32` 沿用本仓 `v429`/`v653` 的既有写法（文档举例传 `0`）。
   失败模式只有一种**可逆**的：1/2 互换了 ⇒ `px` 拿到 y、`py` 拿到 x，整格 WA，交换两个常数即可。
   ⚠️ 若判题报 `ACL error 507035`/`507015`（参数或对齐），先查这一条的 `mask`/`repeatTimes` 口径。
2. **bhead 支在 `bx>1` 上的 tail 序**用的是「批窗 + 环绕补齐」，父包同分支用的是「批窗 + **再扫一遍** `[0,n)`（含重复）」。
   两者只在「head 已满 K 之后仍去重复补」时分叉，而 bhead 只在 fp16 出现，fp16 的多批只有 c8（`bx==1` ⇒ 两段为空、完全重合）
   ⇒ **判题 8 格上不可达**；本包在 `RadiusMinC2C8` 的头上也不区分（只按 `FP16` 取分支）。
3. **32 B 落盘粒度只在软件上自证**：`nbk = nsl & ~3` + `p0/p1` 双 32 B 对齐检查 + 余槽标量存。
   本机 shim **不模拟**该硬件规则（AGENTS §4-1：本地 hostsim 会 100% 全绿）。
4. **fp16 解码**：`DataCopyPad` 精确搬 `2n` 个 `uint16_t` 再 `Cast(rawF, rawH, CAST_NONE, 2n)`，尾 lane 投毒 `1e18f`
   （`d2 ≈ 2e36 < FLT_MAX` ⇒ 不命中、不出 NaN）；本机 golden 用 half 化后的值，与器件侧看到的一致。
5. **本机无 CANN 编译器** ⇒ 不排除 AICore 的编译禁令（如 `(float)(无符号)`，已静态扫描过）或 `LocalTensor<T>` 模板参数
   （`int64_t`/`half`/`uint16_t`/`uint8_t`/`uint32_t` 五种视图）的可用性差异。

---

## 8. 发炮前必做（按 AGENTS 验收顺序）

1. `python -B handoff/gpt/tools/check_scope.py --check` ⇒ 必须 `RESULT: SCOPE OK`；
2. `python -B build/v2218_make.py --check` ⇒ 本包与生成器一致（防手改漂移）；
3. `python -B build/v2218_verify.py` ⇒ `RESULT: PASS`；
4. `python -B build/_suite_vec.py v2218-c2c8-minkernel` ⇒ 29/29（注意：该套 **全部 `bx=by=1`**，对本包的判据零覆盖，
   它绿只证明"父包路径没被弄坏"，**不证明新臂跑过**；
5. `python -B build/v1032_pc.py v2218-c2c8-minkernel`（`bn=40` 判题拓扑）⇒ 报「每核 `ok=0/1` 计数 + `Σnq == m`，
   `B = min(4,m)` 生效后每核查询数 = ⌈m/4⌉」；
6. 用户批准后才发炮；**本包不自行提交平台**。

---

## 9. 台账

| 项 | 值 |
|---|---|
| 包 | `ops/radius/v2218-c2c8-minkernel` |
| 血统 | `v2202-c5-cidfold`（md5 见 §1） |
| 唯一变量 | c2/c8 专用极小核臂 + `B = min(4, m)`（§2.4 论证不可拆） |
| sid | **未发** |
| 均分 | 未发（预期 c2/c8 两格 µs 下降；按 `score = 100/(1+ln(t/tbest)/ln1.5)` 两端各算一遍再报） |
| 体积 | 371 873 B（余 18 127 B） |
| 本机验证 | `build/v2218_verify.py` PASS（22 OK / 0 FAIL，600 用例 599 bit-exact） |
