# v1923-dma-tiling —— 入口 tiling 取法：`GET_TILING_DATA_WITH_STRUCT` → **一次 48 B `DataCopyPad` + `MTE2_S` + UB 逐字段读**

> **状态：未发炮（sid = 未发）。** 本包**未编译进判题机、未上平台**，全部真机时间/收益一律 `[UNVERIFIED]`。
> 本地能证的只有：语义逐字节等价（五门）、`RadiusTilingData` 的 48 B ABI 与 12 槽解码**逐位零误差**（独立 g++ 测试）。
> 真机 legality 的依据是**同平台真实提交物**（见 §2），不是本机实测。

## 0. 一句话

把 kernel 入口那个"框架宏整结构拷贝"换成 **一次 48 B `DataCopyPad` DMA 进 UB + 一个 `MTE2_S` 事件 + 12 条 UB 标量读**：
**0 次标量 GM 读、0 次 `GET_TILING_DATA_*`、0 个 `TPipe`/`TBuf` 内建**。`[CORE-BEGIN]..[CORE-END]` 之内**一个字节没动**。

## 1. 血统、唯一变量、md5

| 项 | 值 |
|---|---|
| 血统包 | `ops/radius/v1791-small-direct-gm`（sid `6b09740885ad43bbe08b4efc`，8/8 Pass，均分 **34.58**） |
| 血统 `op_kernel/radius.cpp` md5 | `849C2E251F4BF0B7F8F81B89C2A31285`（147 817 B） |
| 本包 `op_kernel/radius.cpp` md5 | `A703FC4A5167EC9583992D0FE14CEFE8`（152 158 B） |
| **唯一变量** | `op_kernel/radius.cpp` **L2478–L2539**（一个连续 hunk：**−1 行 / +60 行**，其余 2 460 行逐字节相同） |
| 改动前 | `GET_TILING_DATA_WITH_STRUCT(RadiusTilingData, tiling_data, tiling);` |
| 改动后 | `static_assert` ABI 钉死（13 条）+ 一次 `DataCopyPad(tilUb, tilGm, cpTil, padTil)`（`blockLen = sizeof(RadiusTilingData)` = **48 B**）+ `SetFlag/WaitFlag<HardEvent::MTE2_S>(0)` + 12 条 `tilUb.GetValue(i)` |
| 未动（逐字节相同） | `op_kernel/radius_tiling.h` `1036A15004028CF2B3069319C56A7618`、`op_kernel/tiling_key_radius.h` `C34C69A6DDB6E9922249C51E8A2A1E88`、`op_host/radius.cpp` `C281F275527B9B83538CD82513BFC720` |
| 未动（逐字保留） | `KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIV_1_0);`、`(void)workspace;`、**`REGISTER_TILING_DEFAULT(RadiusTilingData);`**（v460 删两个宏曾 RE；v469 留它 8/8 Pass）、`op.Init / op.SetTiling / op.Process` 调用序列 |
| 编码纪律 | `\r\n == 0`（`radius.cpp` / `radius_tiling.h` 都是 LF-only）；无 `(float)(<无符号表达式>)`、入口段零 `(float)`/`(double)` 强转 |

**为什么只改这一处**：`[CORE-BEGIN]..[CORE-END]`（L59–L2240）是算法本体，8 格语义全在里面；入口只做"把 tiling 交给 `KernelRadius`"。
`SetTiling(const RadiusTilingData &)` 是**按引用**接收（L2254），`tiling_data` 是我们自己的栈上结构体 ⇒ 下游代码路径逐字节不变。

## 2. 形态的一手来源（逐字同构，不是自创）

1. **GDUT `safety_belt_violation_geometry.cpp:199-223`**（`build/v1920_refs_distill/raw_gdut/`，同平台真实提交物）
   `ReadTiling()` 就是：`DataCopyExtParams{blockCount=1, blockLen=<字节数>}` → `DataCopyPad` → **一个事件只等 `MTE2_S`** → 从 UB 取字段。
   原文 L208 明确 `blockLen` 是**字节**（32 B = 8 个 uint32，不是元素数）；L218 用 `til.GetPhyAddr()` 拿裸 `__ubuf__` 指针。
2. **`refs/others/code/op_kernel/pinv_compact.h:24`**（同平台真实提交的算子）：
   `SetFlag<HardEvent::MTE2_S>(0); WaitFlag<HardEvent::MTE2_S>(0);` —— **与本包一字不差**（`pinv_cube_residual.h:174` 同款）。
   ⇒ `HardEvent::MTE2_S` 在本平台**有真机先例**；`ops/radius` 里没有（`v1505` 注释说"全仓无先例"是因为当时没查 `refs/`，
   `v1593-ybulk` 已自行更正过这句）。本包因此**不用** `PipeBarrier<PIPE_ALL>()` 兜底。
3. **官方 `avoid_tpipe_init_in_object.html`**（`build/v1920_refs_distill/REPORT.md` §2.3.5 有原文）：
   类内 `TPipe` 会污染全局 TPipe 指针 ⇒ 编译器对 Scalar 采取保守策略、**不做常量折叠/传播**。
   `GET_TILING_DATA_WITH_STRUCT` 正是在 kernel 函数作用域里建 TPipe/TBuf ⇒ 这条副作用**照样命中**我们的 `KernelRadius`。
   本包把 TPipe/TBuf 彻底去掉 ⇒ 同时命中官方头开销清单第 2、3 条。

## 3. 与 `v469-tilread` 的本质区别（这是本包存在的全部理由）

| | `v469-tilread`（第 223 炮，**已判负**） | 本包 `v1923-dma-tiling` |
|---|---|---|
| 取法 | `__gm__ RadiusTilingData *td_g = reinterpret_cast<...>(tiling);` 然后 **12 条 `td_g-><f>` 标量 GM 读** | **1 次 48 B `DataCopyPad`(GM→UB)** + 12 条 **UB** 标量读 |
| GM 标量读次数 | **12** | **0** |
| 标量读单价 | GM 标量读是**串行延迟链**（v469 实测 12 条 ≈ +5.63 µs @c1 ⇒ ≈0.47 µs/条） | UB 标量读 ≈ **7.4 cycle/次**（`radius.cpp:1560` v867 注释；12 次 ≈ 89 cycle ≈ **0.06 µs**） |
| 判题读数 | 8/8 Pass，但 c1 **+5.63 µs**、c7 +1.93、c8 +3.36 ⇒ 均分 **22.56 vs 23.47 = 净 −0.91** | 未发 |
| 结论 | ⇒ "入口 13 µs 不可能靠换 tiling **读法**拿回来"这句话**只对"12 条标量 GM 读"成立**，不对"1 次 DMA"成立 | 本包测的正是那半句没被证过的推论 |

v469 的机制解读（其 NOTES §6.1 `[INFERENCE]`）是"框架那个宏是**一次 DMA + 一次事件同步**，比 12 条标量读更便宜"。
**这条推论本包第一次被正面检验**：如果宏内部真是一次 DMA，那本包的净收益只剩"省掉 TPipe/TBuf 初始化 + 一次栈上整结构拷贝"；
如果宏内部其实是逐字标量拷，本包应当直接兑现 µs 级收益。**两种都能读出来，这是它值得一发的原因。**

## 4. 真机合法性逐条核对（4 条全部落到"一手先例/静态可证"上）

1. **`REGISTER_TILING_DEFAULT` 必须留**：v460 同时删 `REGISTER_TILING_DEFAULT` + `GET_TILING_DATA` ⇒ RE；
   v469 只删 `GET_TILING_DATA`、留 `REGISTER` ⇒ 8/8 Pass。本包与 v469 同构（**原位保留**，L2478 未动）。
2. **`MTE2_S`**：真机先例见 §2 第 2 条。⚠️ **本地 `shim2dt.h` 的 `HardEvent` 枚举里没有 `MTE2_S`**（只有 …`MTE3_S`=8），
   但本地五门**都不编译入口**（见 §5），所以不影响门禁；这也是本包唯一"本地无覆盖"的原语。
3. **对齐与不越读**：`blockLen = sizeof(RadiusTilingData) = 48 B`（**不是 64 B**）⇒ 一个字节都不越读；
   48 % 8 == 0 满足 32 B 写粒度约束；UB 侧给 **64 B**（`LocalTensor<uint32_t>(VECCALC, 0u, 16u)`），DMA 只填前 48 B。
   `tiling` 是框架下发的 tiling GM 基址（32 B 对齐）—— GDUT 用它做过 `DataCopyPad` 的源（同平台真机 14/14 PASS），这是本条的**唯一依据**。
   `DataCopyPad` 的 `blockCount` 上限 4095（`raw_gdut/..._tiling.h:42`），本包 = 1。
4. **`[CORE-BEGIN]..[CORE-END]` 一个字节没动** ⇒ 8 格语义**构造性等价**；`RadiusTilingData` 的 12 槽顺序按
   `radius_tiling.h` 真实声明顺序（不是猜的）：`n, m, d, k, bx, by, isFp16, ignoreSame, r2, r, spin, qblk`
   ⇒ 字节偏移 `0,4,8,…,44`，`sizeof == 48`。入口里 **13 条 `static_assert`** 把它焊死
   （`__builtin_offsetof` 而**不**用 `offsetof`：后者要 `<cstddef>`，而 `radius_tiling.h` 只 include `<cstdint>`，
   为了"其余 3 个上传文件逐字节相同"就不能加它；`__builtin_offsetof` 是 `offsetof` 的实现本体，clang/gcc 都有）。
   `float r2 / r` 用 `union { uint32_t u; float f; }` **位转**（与本文件 L98 的 fp16 解码同一手法），
   **绝不写 `(float)(uint32_t)`** —— 那是 AGENTS §4 第 7 条的判题机编译错误。

## 5. 门禁现实：**五道本地门对本次改动零覆盖**（必须写清）

`tools/radius_hostsim.py:47` 的 `extract_core` 只抽 `[CORE-BEGIN]..[CORE-END]`；`_suite_vec` / `_suite_cells` / `_suite_seg` /
`v1032_pc` 全部走它，`_prefire_check` 只是**静态文本体检**。而本包改的正是 `[CORE-END]` 之外的入口
⇒ 五门 29/29、8/8、13/13、8/8、0 err 只能证明**"别处没动"**，证不了入口新码能编译/能跑。

所以另建**独立编译测试** `build/v1923_dmatiling/test_tiling_decode.py`（本包专属，不是常设门禁）：
用本机 `g++ 15.2.0` 把入口那 12 行解码逻辑原样搬进 host TU，`#include` **包内真头文件** `radius_tiling.h`，实编实跑。

实测输出（2026-11-28）：

```
static_assert(sizeof(RadiusTilingData) == 48u) + 12 条 offsetof + 尾部无 padding     → 编译通过
typical-c1-like / u32-extremes+float-bits / all-zero / neg-nan/neg-zero              → 12/12 逐位一致
hardcoded-blob-LE（Python struct.pack('<12I') 的 48 B 字节流）                       → 12 槽逐位一致
poison-after-48B（UB 第 48..63 B 全毒成 0xAA）                                        → 12 槽不受影响（不越读）
float-exact-values / float-r-le-0（按数值 + 按位型双向核对）                          → 12/12
RESULT: PASS   （8 条用例、12 槽、失败 0 处）
```

它同时做**源码级契约检查**：7 条必需形态必须齐全（`DataCopyPad(tilUb, tilGm, cpTil, padTil)`、
`blockLen = (uint32_t)sizeof(RadiusTilingData)`、`SetFlag/WaitFlag<MTE2_S>(0)`、`GetValue(11u)`、`sizeof==48u`…），
**代码行里不允许再出现 `GET_TILING_DATA*`**，入口段不允许 `(float)(`/`(double)(`。

## 6. 预期增益 `[UNVERIFIED]` + 预登记判据（先写判据，后看读数）

- 依据：官方 A 类文档「`GET_TILING_DATA` … 拷贝耗时为 **us 级别**」；`build/v1920_refs_distill/REPORT.md` §2.3 记 3.0 µs 量级；
  竞品一手注释「two full struct copies from every launch … matters most on the small shapes」。
  本包相对宏的净差 = **（宏的 TPipe/TBuf 初始化 + 栈上整结构拷贝 + 事件） −（48 B DMA + 12 条 UB 读 ≈0.06 µs）**。
- 现金折算（`v1791` 现役读数 `8.320 / 6.927 / 8.930 / 7.273`，同刻 `tbest` 见 `build\_read_shot.py` 当场打印）：
  µs 四格各降 0.3 µs ⇒ 单格 +0.3 分上下；各降 1 µs ⇒ 均分 **+1.0 左右**。**ms 四格（390~551 µs）上这 1 µs 不可见**。
- **预登记判据（照任务书，不许事后改）**：
  1. **µs 四格（c1/c2/c7/c8）同降 ≥ 0.3 µs ⇒ 机制兑现**，本形态成为入口标准；
  2. **四格全 `|Δ| < 0.15 µs` ⇒ "tiling 读取优化"这条线连 DMA 形态一起永久关闭**
     （注意：这比 v469 的关闭范围更硬 —— v469 只关了"标量 GM 读"，本包关的是"换读法"整条线）；
  3. 中间态（部分格降、部分格在噪声里）：按 §0.6 的逐格重复性读数（c1 ±0.05 / c2 ±0.18 / c7 ±0.15 / c8 ±0.05 µs）判，
     **c2 同时看 c1** —— 只有 c2 动、c1 不动 ⇒ 先怀疑窗口（c2 是全表最灵敏的窗口计，同码可漂 +18%）。
  4. 任何 **RE/WA** ⇒ 本形态作废（退回 `GET_TILING_DATA_WITH_STRUCT`），并把"tiling GM 基址对齐"记为判题机事实。

## 7. 风险与失败模式（按可能性排）

1. **零收益**（最可能）：宏内部本来就是"一次 DMA + 一次事件"，本包只省掉 TPipe/TBuf 与一次栈拷贝 ⇒ 落在噪声里。
   ⇒ 判据 2 就是为它准备的：**读数落在 0.15 µs 内就永久关线，不再换第三种写法。**
2. **编译错误**：`__builtin_offsetof` 被设备编译器拒（**极低**，它就是 `offsetof` 的实现；若真发生：删掉 offsetof 那 12 条、
   只留 `sizeof == 48u`，并把槽位核对挪进 §5 的 host 测试）。
   次级风险：`DataCopyPadExtParams<uint32_t>` 的 `paddingValue` 类型不匹配（本文件 L1037–L1038 已有 `float` 版同款写法，
   `uint32_t` 版在 GDUT/`raw_gdut` 里同款用过）。
3. **RE/WA**：`tiling` GM 基址非 32 B 对齐（框架保证，GDUT 同平台先例）⇒ `DataCopyPad` 报 507035 一类。
   兜底 = 退回宏（本包唯一的兜底，已写在判据 4）。
4. **UB 偏移 0 的瞬时占用**：DMA 目标 0…47 B，落在 `Process()` 自己 `oMK`（偏移 0，256 B 掩码）的地盘上，
   但整段**完全发生在 `op.Init/Process` 之前**、读完立即离开作用域 ⇒ 结构上零冲突（`Process` 首写 UB 是 L1952 的
   `DataCopy(rawH,…)`，也在 offset 0 之外）。若真机出现"掩码脏"，第一件事是改到 `uEnd`（120 KB）之上的空区。
5. **`SetTiling` 仍需 48 B 栈拷贝**：`tiling_data` 是局部结构体、`SetTiling` 再拷进 `td_`。这一段**本包没动**
   （REPORT §2.3.6 的第三个可删点）。留着是为了"唯一变量"——要删它是下一炮的事，且必须另立判据。

## 8. 发炮读数（未发）

| 项 | 值 |
|---|---|
| sid | **未发** |
| 时间 | 未发 |
| 逐格 µs | 未发 |
| 均分 | 未发 |

### 8.1 发炮前本地状态（2026-11-28，逐条实测，日志 `build/v1923_dmatiling/_gates.log`）

| 门 | 命令 | 读数 |
|---|---|---|
| vec | `python -X utf8 -B build\_suite_vec.py v1923-dma-tiling` | **RESULT: PASS（0 / 29 不一致）** |
| cells | `python -X utf8 -B build\_suite_cells.py v1923-dma-tiling` | **PASS（0 / 8）** |
| seg | `python -X utf8 -B build\_suite_seg.py v1923-dma-tiling` | **PASS（0 / 13）** |
| 判题拓扑 | `python -X utf8 -B build\v1032_pc.py v1923-dma-tiling 40` | **PASS（0 / 8，bn=40）** |
| 静态体检 | `python -X utf8 -B build\_prefire_check.py ops\radius\v1923-dma-tiling --parent=ops\radius\v1791-small-direct-gm` | **0 err / 2 warn**（差分 61 行） |
| 入口解码 | `python -X utf8 -B build\v1923_dmatiling\test_tiling_decode.py` | **PASS（8 用例 × 12 槽，失败 0 处）** |
| 编码 | 二进制数 `\r\n` | `radius.cpp` / `radius_tiling.h` / `tiling_key_radius.h` / `op_host/radius.cpp` / 本文件 / 新脚本 **全 0** |

**2 条 warn 的唯一内容**（B2，L2520/L2521）：`新增 flag MTE2_S(0) —— 父包里没有，确认编号不冲突`。
→ 事实：本文件里 `MTE2_S` **只出现这两行**，不存在第二个 `MTE2_S` 事件号；事件号按 (事件类型, id) 独立计，
且 `MTE2_S(0)` 就是 `pinv_compact.h:24` 的同款写法 ⇒ **不冲突**。这条 WARN 是"父包没这个原语"的必然产物，不是缺陷。

> ⚠️ **本地绿 ≠ 真机不炸**（§9 ⑤），而且本包比一般包更露：五门对**入口**零覆盖（§5），
> "新码能不能编译"只有 §2 的先例 + §5 的 host 等价物（`g++`，不是 `ccec`）撑腰。**唯一能一票否决的是第一发读数。**
