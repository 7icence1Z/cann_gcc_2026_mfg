# v2138-us4-tbest — µs 四格的「发射侧固定成本」收尾包（AIV_ONLY + µs TU 裁 ms 专用臂）

> **未发**（本包没有 sid；不得借 `v983` / 父包任何 sid 进台账）。
> 本包**不是** c1/c7/c8 追 `tbest` 的主攻手 —— 那份量化与「为什么同族内到不了 `tbest`」的结论
> 全在 [`build/v2138_us4_tbest/REPORT.md`](../../../build/v2138_us4_tbest/REPORT.md)。
> 本包是那份报告里**唯一还留着的一个可发动作**：把 µs 四格的**发射侧固定成本**再剥一层。

---

## 1. 血统

| 项 | 值 |
|---|---|
| 父包 | `ops/radius/v2125-us4-c8unlock-div32/`（= 会话给定的基线，实测 c1/c2/c7/c8 = `7.107 / 6.900 / 7.420 / 7.007 µs`） |
| 构造脚本 | `build/v2138_mk.py`（只读父包、只写新包；二进制读写 + `\n`，`\r\n` 计数 0） |
| 门禁脚本 | `build/v2138_verify.py`（新建） |

逐文件 md5（父包 → 本包）：

| 文件 | 本包 B | md5 | 父包 md5 | Δ |
|---|---|---|---|---|
| `op_kernel/radius.cpp` | 307 120 | `944a5c671b3cb212789f68262f7eb552` | `6489d70d9c40d9ddd39c5e8e82b34ca3` | +1 098 B（**全是注释**，代码只有 2 行门变） |
| `op_kernel/tiling_key_radius.h` | 4 541 | `c8dafbf103363bd8b71ee42d5259fa28` | `afada4ae46bf3485043760dd0bd40bde` | +1 111 B（3 行新宏 + 注释） |
| `op_host/radius.cpp` | 22 801 | `3a9117f4cbec71b55c9dc38203abcd38` | 同 | **0 B，逐字节相同** |
| `op_kernel/radius_tiling.h` | 1 562 | `1036a15004028cf2b3069319c56a7618` | 同 | **0 B，逐字节相同** |
| 合计 | **336 024 B** | | | < 390 000 B ✅ |

---

## 2. 唯一变量（两处，逐条给到行）

### 变量 A · `op_kernel/tiling_key_radius.h` L48 / L59 / L66
三条 `ASCENDC_TPL_ARGS_SEL(...)` 各追加一行（**作为最后一个参数、后跟 `,`**）：

```c
ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY),
```

- 依据 = `AGENTS.md` §0.5-2 / §4(a)(f)：Tiling 模板编程下 `KERNEL_TASK_TYPE_DEFAULT` **不生效**（死门），
  唯一通道是 `tiling_key_*.h`；写法**逐字照抄真机先例** `refs/others/code/op_kernel/tiling_key_linalg_pinv.h`（用了 10 次）。
- **三条 key 全覆盖是硬性要求**（同页官方原文：只给部分 key 设类型 ⇒ 算子 kernel 编译报错）。
- ⚠️ **本地门禁对这三行零校验力**：CPU 桩把 `ASCENDC_TPL_ARGS_SEL(...)` 定义成变参 `static_assert(true,"")`，
  会吞掉括号内一切（§4(d)）。`build/v2138_verify.py` 只核"三处都在、形态对、别处没动"。
- ⚠️ **判题机已实测过这条路是零**：`v983-kt`（= `v982` 逐字节同内核 + 同一行宏）8/8 Pass，
  `c1 −0.010 / c7 +0.067 / c8 +0.087 µs`（噪声内），**ms 三格也动了**：`c3 −1.20% / c4 +0.56% / c5 +0.88% / c6 +0.35%`
  ⇒ 本包对 AIV_ONLY 的预期收益 = **0（含微负风险）**，加它只是为了"不欠这一行"并给下面变量 B 兜住类型面。

### 变量 B · `op_kernel/radius.cpp` L3231 / L3245
两处 `if constexpr (!USE_CSR) { … RadiusTile4Scan<DD,{false,true}>(…) }` → `if constexpr (!SMALL_US && !USE_CSR)`。

- `RadiusTile4Scan` 是 **ms 专用臂**（400+ 行 `noinline`）。`SMALL_US=1` 的 µs 四格在
  L3208 就被 `RadiusSmallDirect`（c1/c7/c8）或 `RadiusRunSegVec`（c2）接走，**这条臂一次都不会执行**；
  唯一残留成本是"同 TU 里多出来的 4 个模板实体 × 2 条 key = 8 份生成码"。
- 机制先例 = `v2030` 对 `USE_CSR` 轴做过同一件事（`if constexpr` 假分支 ⇒ 不实例化 ⇒ 生成码消失）。
- **代价面（刻意量化过的对手）**：`v2029` 实测同 TU +5 000 行 ⇒ c3 `69.7 → 77.6 µs`（+7.9），
  证明"同 TU 帧体积"对**短内核**发税；但 `v1031-netdel`（净 −677 B）仍 **−4.536 均分** ⇒
  **税不按字节计**，本包只按"每核串行操作数不增"报账（本包串行操作数 **一条不增**）。
- 对 ms 四格 **逐字节等价**：`SMALL_US=0` 时 `!SMALL_US && !USE_CSR` ≡ `!USE_CSR` ⇒ 生成码不变（本包不碰 ms 代码路径）。

### 为什么两处不能拆
① 单独 A：`v983` 已判零，**拆开就是再烧一发已知零**；
② 单独 B：预期量级 ≤ 0.2 µs，低于 `AGENTS` §0.6 的**发炮判据（预期均分 > +0.5）**；
③ 两者是同一个物理量（**µs 四格的每核固定开销**）的两个付法面，且都是"构造上不可能变慢"
   （A 少启一类核、B 删不可达代码），合起来才有机会落在可观测带里。**这是"必须合"的唯一理由，不是堆料。**

### 预期增益 + 预登记判据
- 预期：**c1/c7/c8 各 0 ~ −0.3 µs，c2 0 ~ −0.2 µs**〔`[UNVERIFIED]`〕；均分 **0 ~ +0.4**。
  乐观依据只有一个：`t0(20)=5.090` 占 c1 的 71.6%，而官方 §4(f) 明确点名"纯 Vector 算子被混合启动时
  Cube 核无指令仍产生核启动/初始化头开销"，`v983` 的 0 读数只否掉了它**在我们的 TU 上**的可测性。
- **预登记兑现条件**：`c1 ≤ 6.95 ∧ c7 ≤ 7.28 ∧ c8 ≤ 6.90`（即三格同向 ≥ 0.12 µs）⇒ 记"机制兑现"。
- **预登记反证条件**：`c1 ≥ 7.06 ∧ c7 ≥ 7.37 ∧ c8 ≥ 6.96`（三格全在噪声内）⇒ **AIV_ONLY + TU 裁臂整族关闭**，
  本线（发射侧）与 `v983` 合并计为"两次零结果"，**不再派活**。
- **ms 四格的红线**：`c3/c4/c5/c6` 任一格 `> +1.0%` 即视为"TU 裁臂伤到 ms"（理论上不可能，因为生成码等价）⇒ 立即回滚。
- 逐格成本/收益换算（当前 `tbest`：c1 `5.130` / c2 `4.477` / c7 `5.197` / c8 `4.660`）：
  每 −0.1 µs ⇒ 均分 `+0.137 / +0.107 / +0.121 / +0.112`。

---

## 3. 为什么这不是已封方向的重发

| 已封条目 | 与本包的区别 |
|---|---|
| `v950-aivonly` / `v960-aivonly`（死门） | 它们改 `KERNEL_TASK_TYPE_DEFAULT`，在 Tiling 模板编程下**不生效**；本包改的是唯一有效通道 |
| `v983-kt`（零结果） | 同一行宏，但那是**单变量只有 A**（内核逐字节同、TU 没裁）。本包的变量 B（µs TU 裁 8 份 ms 生成码）**从未与 A 同时出现过** |
| `v385-onekey`（`.o` −48.5% ⇒ −0.70 分） | 那是**单枚举编译**（改编译期 key 集合、动了 host 选择面）；本包 3 条 key 一个不少，只删不可达函数体 |
| `v970-tplkt`（同 A，未发） | 同一写法；`v970` 若已发则本包 A 段与其重复，**但 B 段仍独立**（见上条） |

---

## 4. 本地全门读数（`python -B build\v2138_verify.py` → `RESULT: PASS`）

| 门 | 读数 |
|---|---|
| 0) v2138 唯一变量静态门 | **27/27 OK**（AIV_ONLY 3 处末参形态、两处门 `!SMALL_US && !USE_CSR`、`RadiusTile4Scan` 只剩 2 处调用、定义与 `noinline` 都在、host 与两个头文件与父包逐字节同、4 文件 336 024 B、CRLF 0、禁词 0、`noinline` 5 处未删） |
| 0g) 父包 v2125 的 25 项静态门（血统） | 全 OK（`&31u` 32 B 闸、`qa={1,2,4}`、`ze&3`、`RadiusDivT` 全特化、L3 站点 4 处、入口 qa…） |
| 1) us4 四格（`bn=1` 旧口径） | 8/8 PASS，`diff=0`（c1/c7 × n∈{256,300}，c2/c8 seg 回归） |
| 1b) us4 四格 · **全核薄路覆盖**（写窗口 `[0,n)`→`[0,m*k)`） | **`smOk=15/15`**（c1-f32-n256/n300、c7-f16-n256/n300），c2/c8 seg 4 例 `smOk=0/16`（应然：走 `RadiusRunSegVec`） |
| 2) 40 线程真同步 CSR（c3/c4/c5/c6） | `ok=40/40`、`unw=0`、`viol=0`、`A==B:True`、`nq=4096/1252/8192` 全 PASS |
| 3) 29 用例 × `bn∈{1,40}` | **58/58 逐字节相同** |
| 入口矩阵（`v2125_verify.part2_entry`） | **74 格 PASS 74 / FAIL 0**（含 `c8-m30-k*` / `c8-m75-k*` / `c1-f32-n256` / `c7-f16-n256` 全组合，`lock=1 diff=0`） |
| 0f) 官方 `build/_suite_vec.py` | **rc=1，且父包 `v2125` 同样 rc=1** ⇒ 冻结桩 `build/research/2dtile/shim2dt.h` 比这条血统的 API 面旧（缺 `HardEvent::MTE2_S`、`Sort32/MrgSort/MrgSortSrcList`、`GatherMask(uint8_t)` 重载）⇒ **既有门禁缺口，与本包无关**；权威替代 = §3 那一行（58/58）。冻结桩按纪律**未修改**，证据留 `build/v2138_verify_out/suite_vec.log` |

> 本地门**只证语义**。"AIV_ONLY 省不省时间""TU 变小会不会更快"本机一律无法回答 ⇒ 上文全部 `[UNVERIFIED]`。

---

## 5. 边界自检

- 只新建 `ops/radius/v2138-us4-tbest/`、`build/v2138_mk.py`、`build/v2138_verify.py`、`build/v2138_us4_tbest/`、
  `build/v2138_verify_out/`；**既有包 / `tools/` / `data/` / `refs/` / 既有 `build/` 脚本 / `AGENTS.md` 一个字节未动**。
- `workspace` 仍为 0（host 逐字节未动）⇒ 无 1.1 ms 固定罚。
- 禁词 0：`Muls<int32_t>` / `Duplicate<int64_t>` / `CAST_FLOOR` / `Select(` / `PRINTF` / `getenv`；
  `(float)(` 20 处与父包逐处相同（全是合法的 `(float)(int32_t)(…)`）。
- `noinline` 5 处一处未删（`RadiusGlobalCSR` / `RadiusGridScan` / `RadiusQueryCells` / `RadiusTile4Scan` / `RadiusUbDirect`）。
- c3/c4/c5/c6 代码路径**零改动**（`SMALL_US=0` 时两处门与父包等价）。
- **未提交平台**（本会话禁止）。
