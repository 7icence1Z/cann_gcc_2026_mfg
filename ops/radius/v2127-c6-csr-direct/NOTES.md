# v2127-c6-csr-direct —— c6 进 CSR 的「直接写回」态（**未发炮：经核为 no-op**）

> **sid = 未发。** 本包**不提交判题**（lead 明确要求 + 本地核出它对 c6 收益恒为 0）。
> 保留它的唯一理由是：它是把 T31 的 507015 修法**做干净**的那一版（`RADIUS_TAILPAD`），
> 并且把「垫存区预算」这条硬约束量化了 —— 那是后续任何 c6 进臂方案都必须先满足的条件。

## 0. 三句话结论

1. **lead 的 plan B 逐字实现是非法的**：per-row `DataCopyPad(..., {1u, kk*8, 0,0,0})`，
   `qi*kk*8 % 32` 与 `kk*8 % 32` 在 `k % 4 != 0` 时都非 0 ⇒ 真机必 507035（详见 §3）。
   落地版改成 `RADIUS_TAILPAD`（32 B 整倍数前缀走 DMA + 尾部 ≤3 元素标量存），语义严格等价。
2. **但垫存区预算把 kW 档卡在 `rst <= 2k`**：`k <= 4` 全部 `return false`、`k = 4` 恰好等号也被 32 B 尾差挤掉 ⇒ 只有 `k >= 5` 能进臂。
3. **T31 的 c6 Runtime Error 发生在「没有垫存区」的那一档**（`kScal`）⇒ 反推 `k(c6) in {1,2,3}`
   ⇒ 本包对 c6 **零收益**（逐格应与 `v2122-t32-clean-c3c4c5` 完全一致）。要兑现必须做 §9 的 Option C。

## 1. 血统（md5 逐字节对账，全部 `LF`）

| 角色 | 包 | 文件 | md5 |
|---|---|---|---|
| 祖父 | `v2116-t29-combo` | `op_kernel/radius.cpp` | `f215457a977a5f2d7104b04cf551a31f` |
| 祖父 | `v2116-t29-combo` | `op_host/radius.cpp` | `0fecb0d80f030b3da24c74daea503df4` |
| 祖父 | `v2116-t29-combo` | `op_kernel/radius_tiling.h` | `1036a15004028cf2b3069319c56a7618` |
| 祖父 | `v2116-t29-combo` | `op_kernel/tiling_key_radius.h` | `afada4ae46bf3485043760dd0bd40bde` |
| 父 | `v2122-t32-clean-c3c4c5` | `op_host/radius.cpp` | `b5b6202a72dd6e83a660d9f0013ab8be` |
| 父 | `v2122-t32-clean-c3c4c5` | `op_kernel/radius.cpp` | `5f2bad9a18c3eb974b464f77cd4fdf79` |
| 父 | `v2122-t32-clean-c3c4c5` | `op_kernel/radius_tiling.h` | `1036a15004028cf2b3069319c56a7618` |
| 父 | `v2122-t32-clean-c3c4c5` | `op_kernel/tiling_key_radius.h` | `afada4ae46bf3485043760dd0bd40bde` |

父包判题事实（lead 提供）：`v2122-t32-clean-c3c4c5` **8/8 Pass**，c6 `190.468 us`。

## 2. 唯一变量（逐文件逐行）

本包相对父包只做一件事：**把 c6 一类（`k % 4 != 0`）的 kW 写回长度合法化，并让 c6 走 CSR**。
改动 6 处，全部在 `op_kernel/radius.cpp` 与 `op_host/radius.cpp`：

1. `op_host/radius.cpp`：`kAny_h = (DD==2) && !FP16 && (a.k>=1) && (a.k<=63) && (a.n>=256) && (a.n<=8192) && (a.m<=163840)`；
   配套三道门改成 `n >= (kAny_h?256:4096)`、`m >= (kW_h?1024:512)`、`m <= (kAny_h?163840:131072)`。
2. `op_kernel/radius.cpp` L3751–3784：新增 `RADIUS_TAILPAD` 宏，**替换**父包的 `RADIUS_ROWSCAL`。
3. `op_kernel/radius.cpp` L3792–3796：`RadiusAlnProbe` 追加探针 **id 24 = `blockLen % 32` 残差**
   （id 20/21 语义不变，保持与旧读数可比）。
4. `op_kernel/radius.cpp` L3821–3822：`kAny` 门按上面 host 谓词逐字对齐（40 核同判据 ⇒ 一致）。
5. `op_kernel/radius.cpp` L3876 / L3932–3936：布局只剩一态 —— `stB = kW ? align32(4*rst*m) : 0`、`qsMin = nqA`、
   无 `si` 循环、无 `kScal` 态。
6. `op_kernel/radius.cpp`（`build/v2127_patch.py` 落地，净 **-931 B**）：删 `kScal` 标量写回臂，
   6 处 `if (kW && kScal) {...} else if (kW)` 收敛成 `if (kW)`，两条批量写改为
   `RADIUS_TAILPAD(gO1|gO0, a.o1|a.o0, (q0+tb)*kk, u.row64(), nb*kk)`。

体积（实测 `os.path.getsize`，全部 `CRLF = 0`）：`op_kernel/radius.cpp` **301 284 B**（父 299 528 B，**+1 756 B**：
宏与注释 +，删 `kScal` 臂 -2 580 B + 两处落盘改写 +）；
`op_host/radius.cpp` 23 719 B；`radius_tiling.h` 1 562 B；`tiling_key_radius.h` 3 430 B
⇒ **4 文件上传总量 329 995 B**（< 390 000 B）；`GetWorkspaceSizes(1)[0] = 0`。

## 3. 32 B 对齐证明（为什么 plan B 逐字版不能用）

**规则真源**：`FACTS.md` §12.26 L1191–1205 规则 1 —— `DataCopyPad` 的 **`blockLen` 也必须是 32 B 整倍数**，
不只是基址 / 行跨步。实测代价：`v862` 的 `blockLen = (c1-b0)*8 in {8,24,56,168} B` ⇒ c4 Runtime Error。
官方给的方向（L1205 逐字）：「长度不齐就把尾部 <=3 个元素改标量写」。

**plan B 逐字版为什么非法**（`kW` ⇔ `kk = k % 8 != 0`，`rst = align8(kk)`）：

| 量 | k=5 | k=6 | k=7 | 判据 |
|---|---|---|---|---|
| 目的基址 `qi*kk*8 % 32` | `qi*40 % 32` 随 `qi` 变 | `qi*48 % 32 = 16*qi % 32` | `qi*56 % 32` 随 `qi` 变 | 必须 ≡ 0 |
| 长度 `kk*8 % 32` | `40 % 32 = 8` | `48 % 32 = 16` | `56 % 32 = 24` | 必须 ≡ 0 |

⇒ 基址与长度**同时**违规，且 `kk*8 % 32 = 0 ⇔ kk % 4 = 0`，与 `kW` 的定义直接冲突。

**`RADIUS_TAILPAD` 为什么恒合法**：`_hd = ((_np*8) & ~31) >> 3` ⇒ 前缀长度 `_hd*8 ≡ 0 (mod 32)` 按构造成立；
尾部 `_hd .. _np` 至多 3 个元素走 **标量 GM 存**，而 AGENTS §4 条 1 的 32 B 写粒度只管**向量 / DMA 写**，
标量存不受约束。落点区间与原式逐元素相同 ⇒ 不多写一个字节，因此也不越界。

**本地可读证据**：`RPAD`（探针 20/21/24）对每一次落盘记账 —— 20 = 受检次数、21 = 基址/8 B 违例、
24 = `blockLen % 32` 残差。`build/v2127_verify.py` 直接解析 `@ALN32 resid=` 行。

## 4. §为什么本包是 no-op：垫存区预算

垫存区是从 **o0 平面**里切出来的（`stOff = o; o += stB`），因此必须与 o0 的其它平面共存：

```
stB_full = align32(4 * rst * m)        // 每行 rst 个 int32 槽，全 m 行
gO       = 8 * m * k                   // o0 平面总字节 = m 行 * k 个 int64
容量闸    : hB + nqA*qStep + npA*pSE + stB + 32 <= gO
```

`hB + nqA*qStep + npA*pSE` 已是 o0 的定常开销，垫存区要挤进剩余空间 ⇒ 近似条件

```
4 * rst * m + 32 <= 8 * m * k   <=>   rst <= 2k - 32/(4m)   <=>  rst < 2k  （m >= 1 时右式恒成立）
```

逐 k 代入 `rst = align8(k)`：

| k | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|
| rst | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 8 |
| `rst <= 2k` | 8<=2 ✗ | 8<=4 ✗ | 8<=6 ✗ | 8<=8 **等号**（+32 B 尾差 ⇒ 仍 ✗） | ✓ | ✓ | ✓ | ✓ |

⇒ **`k <= 4` 全部回退到工厂标量链，`k >= 5` 才进臂**。

**反推 c6 的 k（本包不走这一步就没法解释 T31 的 RE）**：T31 只在**没有垫存区**的 `kScal` 档写过
`{1u, nb*kk*8}` 的批量落盘（有垫存区时写的是 `rst*4`，天然 32 B 齐）。既然 c6 在 T31 上 RE，
它必然落在 `kScal` 档 ⇒ 垫存区装不下 ⇒ `rst > 2k` ⇒ `k in {1,2,3,4}`；
而 `k = 4` 会让 `kk % 4 = 0`（不算 `kW`）⇒ **`k(c6) in {1,2,3}`**。
本包删掉 `kScal` 之后，这三个 k 全部 `return false` ⇒ c6 读数应与父包**逐格相同**。

## 5. ⚠️ 与上一条冲突的模型读数（必须记下来，不许隐去）

`build/v2127_verify.py` 第 1 段对 40 核 × 全部批次做了穷举：`nq` 两端都按 `qa` 量化
（`q0 = (q0r/qa)*qa`、`q1 = (bid==39)?m:(q1r/qa)*qa`），`rowB` 也按 `qa` 量化 ⇒ **`nb` 恒是 `qa` 的整倍数**
⇒ 在本包 39 个形状上，旧式 `{1u, nb*kk*8}` 的 `nb*kk*8` **也**恒为 32 B 整倍数（违例批次 Σ = 0）。

⇒ 「T31 因末批 `nb` 不齐而 507015」这条因果**在本模型下不成立**，**[UNVERIFIED]**：
T31 的 RE 真因必须在判题机上用 probe 24 复测（或逐字读回 T31 那一版的 `rowB` 量化有没有）才能定论。

本包的正确性**不依赖**这条因果：`TAILPAD` 对任何 `_np` 都合法（§3），最多是「多一层 32 B 取整」。
但这条冲突必须留在台账里，不许拿它当已证事实引用。

## 6. 预登记判据

**本包：不发。** 它没有可兑现的收益（§4），发出去只占额度、且会把「c6 已进 CSR」这句话变成假账。

**后续（若把 §9 的 Option C 落地后一起发）**，预登记：

1. `c6` 逐格 `us <= 170.0`（对照 `v2122-t32-clean-c3c4c5` 的 `190.468`）—— 反证：若 `>= 185` 判负；
2. **8/8 Pass**，且 `c3/c4/c5/c7/c8` 逐格 `|Δ| < 0.5%`（`kW` 之外的分支不许被体积税碰到）；
3. 本机侧必须给出：40 核 `ok=40/40`、`Σnq == m`、`unwritten == 0`、probe 20/21/24 残差 = 0。

## 7. 验证（本地，`build/v2127_verify.py`，新建脚本，不是常设门禁）

四段：① 布局模型（40 核 × 全批枚举）② 编译 A（`RADIUS_HAVE_VEC` 未定义 = 出厂标量链，**金标**）
③ 编译 B（40 线程真同步 CSR 臂）+ 39 例 `A == B` 逐字节 + 负对照 ④ `us4` 29 形状 × `bn in {1,40}` 全量 golden。

- 边界（AGENTS §4 条 6、盲点 1）：`build/v2098_us4/shim2098.h` **不实现任何对齐规则** ⇒ 本地绿不构成真机证据；
  有信息量的只有 ① 的模型、③ 的 `A == B`（逐字节）、以及运行时探针计数。

**实测结果（`build/v2127_verify.out.txt`，`RESULT: PASS`，exit 0）**

| 段 | 读数 |
|---|---|
| ① 模型（40 核 × 全批枚举，39 形） | 17 个 c6 形进 CSR；旧式违例批 Σ = **0**（见 §5 的冲突）；`kW` 且 `k<=4` 的形全部 FALLBACK |
| ③ `A == B`（39 例逐字节） | **39/39 相等**；`ok=40/40` 的 **19** 例、`ok=0/40` 的 **20** 例（全核一致回退）；`unwritten = 0/0`；`aln32 = 0`；`Σnq == m` |
| ④ 负对照 C（前缀 blockLen 强制短 8 B） | `c6-k5`：探针 24 触发 **2080** 次、resid 恒 **24** ⇒ 记账通路是活的；`c6-k3`（回退档）：0 次（符合预期） |
| ⑤ us4 29 形状 × `bn in {1,40}` | **58/58 `diff == 0`** |

**「c6 是 no-op」在本包自己的读数里就能看见**：`c6-k1 / k2 / k3 / k3-m53 / k4` 全部 `ok=0/40` ⇒ 40 核一致
`return false` ⇒ 走工厂标量链。若 `k(c6) in {1,2,3}`（§4 的反推），判题 c6 读数应与父包同为 `190.468 us` ——
**本包不发炮，这一条不做实测**。

## 8. 否掉的候选（供台账，避免重复走）

1. **plan B 逐字版**（per-row `DataCopyPad(..., {1u, kk*8})`）：非法（§3）。
2. **删 `kScal` 只留垫存区**（本包现状）：对 c6 是 no-op（§4）。
3. **`if (kW && !spOK) { return false; }` 早退**（把慢臂整族踢出 kW）：**禁止**。
   `spOK = useHalo ? true : ((qn>=2) && (real>=64) && (al64<=nmax))` 再被 `spCal && (al64<=spNmax)` 收紧，
   其中 `qn` / `real` / `al64` **都是每核量** ⇒ 40 核不一致 ⇒ 早退的核错过后面的 `syncAll()#4/#5/#6`
   ⇒ `returncode=-9` / `cpu_timeout`（AGENTS §4 条 3）。
4. **把垫存区搬到 o1 平面**：o1 的行区正是本核要写的那些行 ⇒ 自覆盖；且 `workspace=0` ⇒ GM scratch 永久禁用。

## 9. 唯一可行方向（Option C，未落地，留给下一炮）

在 **S5 的批尾就地压实**，彻底删掉垫存区（`stB = 0`），于是 `k <= 4` 也能进臂：

```
S5 批尾（`u.row32` 里已是 nb 行 × rst 槽，前 kk 槽是真实命中）：
    GatherMask(u.spA, u.row32, <周期掩码 周期 rst 选前 kk 槽>, true, nb*rst)   // -> nb*kk 紧行
    Cast(u.row64(), u.spA, nb*kk)                                             // int32 -> int64
    RADIUS_TAILPAD(gO1, a.o1, (qi_first)*kk, u.row64(), nb*kk)                // 基址需 qi_first % qa == 0
```

三个必须先解决的不变量（这一炮没做完就是因为它们）：

1. **批起点必须 `qa` 对齐**：`nb` 要在 `kW` 下向下取整到 `qa` 的整倍数（`rowB` 已经这么做了，`nq` 的循环变量还没）。
2. **掩码不能借 `u.msk`**：`spOK` 臂里 `u.msk` 是 `CompareScalar` 的命中掩码（本批要用的），
   周期掩码得借 `u.spB`（`spB` 只在 `qsArm` 用，而 `qsArm -> spOK = false` ⇒ 该臂里它是死的）。
3. **四条臂都要有合法落点**：`spOK`（批量，好改）、`real==0`（批量，好改）、
   `real>0 && useHalo`（逐查询）、`real>0`（逐查询）—— 后两条要么按 `qa` 组批，要么证明其不可达
   （`useHalo -> spOK = true`，所以 `real>0 && useHalo` 在 `spOK=false` 时**结构上不可达**，
   只剩 `real>0` 那条逐查询全扫臂需要按 `qa` 组批）。

## 10. 文件清单

`op_host/radius.cpp`、`op_kernel/radius.cpp`、`op_kernel/radius_tiling.h`、`op_kernel/tiling_key_radius.h`、`NOTES.md`
（4 个上传文件全 `LF`、总 **329 995 B**，`build/_prefire_check.py` ⇒ `RESULT: PREFLIGHT OK (err=0 warn=0)`）。
