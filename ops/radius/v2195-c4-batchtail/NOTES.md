# v2195-c4-batchtail —— `!spOK` 臂「逐查询串行尾」批化

> **状态：本机全门禁 PASS，`sid = 未发`（并按预登记判据判为「不发炮」）。**
> **实测结论先写在最前面（与派单假设相反，请先读 §5）：c4 / c5 在判题口径下根本不进这条臂**
> —— c4 的 22 271 条查询里只有 **1 条**落在 `!spOK`，c5 的 5 111 条里只有 **9 批 / 0 条查询**级别的旁路。
> 所以本包的**真实收益 = 0**（c4/c5 逐字节不变），它是一次**定位复核**，不是一次提速。

---

## 0. 血统与文件指纹

| 项 | 值 |
|---|---|
| 血统（父包） | `ops/radius/v2192-ms-tail3del`（T69 **8/8 Pass**，均分 **38.92**；本仓 T69 基线） |
| 父包 kernel | `op_kernel/radius.cpp` **314 556 B / 5 760 行 / md5 `5322c8ba22d5aabc3f5ebc92d5e326d6`** |
| 本包 kernel | `op_kernel/radius.cpp` **318 292 B / 5 803 行 / md5 `de376fe0664c22c2a25b78977343127e`** |
| 体积差 | **+3 736 B / +43 行**（全部落在 L4902–L5030 的 `!spOK` 臂，见 §2） |
| CRLF | 4 文件全部 **0** |
| `op_host/radius.cpp` | 22 801 B，md5 `3a9117f4cbec71b55c9dc38203abcd38` —— **与父包逐字节相同** |
| `op_kernel/radius_tiling.h` | 1 562 B，md5 `1036a15004028cf2b3069319c56a7618` —— **相同** |
| `op_kernel/tiling_key_radius.h` | 3 430 B，md5 `afada4ae46bf3485043760dd0bd40bde` —— **相同** |
| `workspace_bytes` | **0**（`currentWorkspace[0] = 0` 字面量仍在 host 侧，未动） |
| `__attribute__((noinline))` | **5 → 5**（不增不减） |
| 源文件上限 | 318 292 B `< 390 000 B` ✅ |

> **只有 kernel 一个文件被改**，另 3 个上传文件逐字节等于父包 ⇒ 任何读数差异都只能来自 §2 那 7 个 hunk。

---

## 1. 唯一变量（逐行，父包行号 → 本包行号）

改动**全部**在 Stage 5 主批循环 `while (q < qm)` 的 `!spOK` 臂内（原 L4901 `} else {` 之后）。
7 个 hunk = **3 处插入 + 4 处替换**，行号带见 `build/v2195_verify.py` 的 hunk 审计（父 L5760 → 本 L5803）：

| # | 父包位置 | 本包位置 | 内容 |
|---|---|---|---|
| ① | L4902（空） | **L4902–L4941（40 行）** | 22 行注释 + `const bool qTailB = …` (L4925) + `uint64_t nhb[16]` (L4928) + **整批 gather 块** (L4929–4941) |
| ② | L4905（空） | **L4945–L4946（2 行）** | `LocalTensor<int32_t> hsl = u.hits[(uint32_t)(qTailB ? (tq * as) : 0)];` + `if (!qTailB) {` |
| ③ | L4920（空） | **L4962（1 行）** | `}`（把父包那 3 条逐查询尾操作收进 `if (!qTailB)`） |
| ④ | L4921 | **L4964** | `const int32_t nhx = (int32_t)(qTailB ? (int32_t)nhb[tq] : (int32_t)nh);` |
| ⑤ | L4934 | **L4977** | `Muls(qkf, u.hits…, -1.0f, pad8)` → `Muls(qkf, **hsl**…, -1.0f, pad8)` |
| ⑥ | L4950 | **L4993** | `Cast(qpl, u.hits…, CAST_NONE, pad8)` → `Cast(qpl, **hsl**…, CAST_NONE, pad8)` |
| ⑦ | L4983 | **L5026** | `RadiusBitsToFloat(((uint32_t)u.hits).GetValue(t))` → `RadiusBitsToFloat(((uint32_t)**hsl**).GetValue(t))` |

### 1.1 机制

父包在本臂对**每条查询**各做一遍：

1. `if (qsArm) { Duplicate(u.hits, -1.0f, 96u); PipeBarrier<PIPE_V>(); }` —— 96-lane 哨兵预填；
2. `GatherMask(u.hits, u.ppj, u.msk[(tq*as)/32], true, al, {1,1,0,0}, nh)` —— 落到**同一条** `u.hits[0,96)`；
3. `PipeBarrier<PIPE_ALL>()` —— V→S，让 `nh` 与命中值对本查询可见。

① 与 ③ 都是「整批一次就够」的操作，却因为 ② 复用同一槽而被绑成逐查询串行。本包把槽**按查询切片**：

```
查询 tq 独占 u.hits[tq*as, tq*as + as)      // as = al（al>0 时）⇒ nh ≤ al ≤ as，gather 绝不越槽
批首：Duplicate(u.hits, -1.0f, w) + 1×PipeBarrier<PIPE_V>     // w = nb*as，覆盖 [0,w) ⊇ 每槽前 96 lane
整批：nb 次 GatherMask 连发（槽互不重叠，中间只插 1 周期级 PipeBarrier<PIPE_V>，与 v2091 spOK 臂同构）
      + 整批**一次** PipeBarrier<PIPE_ALL>
消费：与父包逐字同构，只把源槽换成 hsl = u.hits[qTailB ? tq*as : 0]
```

`!qTailB` 时 `hsl ≡ u.hits[0]`、`nhb[]` 不被读、`nh` 仍由父包那次 `GatherMask` 填 ⇒ **父路径逐字等价**
（这是本包能给出「A/B 逐字节相同」的结构原因，而不是靠调参碰运气）。

### 1.2 三道硬门（任一不满足即原样退回父路径）

```cpp
const bool qTailB = (!kW) && (nb >= 2)
                    && ((nb * as) <= (int32_t)RadiusCsrUB<DD>::pcap)   // 槽区不越 pcap
                    && ((2 * nb * kk8) <= (int32_t)RadiusCsrUB<DD>::pcap); // 批尾 row64 视图不越 pcap
```

| 门 | 理由 |
|---|---|
| `!kW`（`k % 8 == 0`） | 只碰 `kk8 == kk` 档。`kW` 档 `kk8 > kk`，`[cnt,nc8)` 的 `-1` 依赖另一套垫存机器（见 L5010–5015 注释），不动 |
| `nb >= 2` | 单查询批无可批之物，白付一次全区间铺底 |
| `nb*as <= pcap` | `u.hits` 就是 `pcap` 个 int32 lane 的 arena；槽区 `[0, nb*as)` 必须全在内 |
| `2*nb*kk8 <= pcap` | 批尾 `Cast(u.row64(), u.row32, …)` 把 `u.hits` 当 **int64 视图**用，需 `2*nb*kk8` 个 int32 lane；与槽区**同一块 UB**，两块各自不越才安全（二者生命期互斥：所有 gather 都在批尾 Cast 之前完成） |

> 保守取向：**宁可退父路径也不赌边界**。本地 `nb ≤ 16`（`TbB` 被钳到 16）、`pcap = 4096` ⇒ 两道容量门实际恒成立，留着是为了「判题机 `pcap` 万一不是 4096」时不越界。

---

## 2. 为什么这不是已闭方向

| 已闭方向（AGENTS §0.5 / §9 ⑰） | 本包为什么不同 |
|---|---|
| 「屏障整族关闭（§0.5 第 3 条）」 | 已闭的是**换原语**（`PipeBarrier`→flags）与「减数量」，结论是一道 ≈1.04 cycle、**不要为屏障本身派活**。本包不是为屏障派活：删屏障是**批化的副产物**，主改动是「把逐查询 `Duplicate` + `GatherMask` 的槽复用解开」。 |
| 「写端攒批 / 空槽预填（§0.5 第 4 条）」 | 本包不碰 `o0/o1` 写回、不碰预填形态（哨兵 `-1.0f` 的值、lane 数、位置全同，唯一变化是从「每查询 96 lane」改为「每批 `nb*as` lane 一次」）。 |
| 「每查询一次 V→S（§0.1 / `q-vs` 在研）」 | **同族但不同实现**：`q-vs` 要的是「把查询铺进向量宽度」的**量级**变化；本包只把**已经存在**的 V→S 从每查询一次降到每批一次，且只在一条**旁路**上。 |
| 「逐查询 GM DMA of hits（v378）」 | 完全不动 GM，不新增任何 DMA（`pCN` 仍是父包的逐查询标量存）。 |
| 「`PipeBarrier<PIPE_V>` 相邻 UB 读写纪律」 | 逐字遵守：批首 `Duplicate` 后 1 道、连发之间 `nb-1` 道、批尾 1 道 `PIPE_ALL`（与 v2091 spOK 臂同构）。 |

---

## 3. 静态门（`build/v2195_verify.py --static` ⇒ **PASS，0 项失败**）

```
4 文件（本包）：
  op_host/radius.cpp               22801 B  md5=3a9117f4… CRLF=0  OK
  op_kernel/radius.cpp            318292 B  md5=de376fe0… CRLF=0  OK
  op_kernel/radius_tiling.h         1562 B  md5=1036a150… CRLF=0  OK
  op_kernel/tiling_key_radius.h     3430 B  md5=afada4ae… CRLF=0  OK
与父包逐字节对照：3 个非 kernel 文件全部 IDENTICAL
hunk 审计：7 个 hunk，**全部**落在 !spOK 臂（L4895–L5035 带内），无一例外
守恒计数（只数代码行，注释里提及不算）：
  noinline             5 / 5      Δ+0   OK
  PipeBarrier<PIPE_V>  284 / 282  Δ+2   OK（批首 1 + 连发间 1）
  PipeBarrier<PIPE_ALL>131 / 130  Δ+1   OK（整批一次，原逐查询那道已收进 if (!qTailB)）
  GatherMask(           38 / 37   Δ+1   OK（批化连发 1 处）
禁用构造（父/子）：And<uint8_t> 0/0、And<int32_t> 0/0、Or<uint16_t> 0/0、Muls<int32_t> 0/0、
                  Duplicate<int64_t> 0/0、Select( 0/0、(float)(unsigned…) 0/0、CAST_FLOOR 0/0
workspace=0 字面量：1 处
```

---

## 4. 32 B / UB 对齐审计（本机唯一能「证明」的一类真机风险）

父包在这块 UB 上有三处 32 B 纪律：`u.hits` 的**基址**（`oHT`，32 B 对齐）、`Duplicate` 的**长度**、`DataCopyPad` 的**块粒度**。
本包三处逐一核过（并做穷举脚本化证明，`build/v2195_verify.py:align_proof`）：

| 断言 | 证明 | 穷举 |
|---|---|---|
| 槽基址 `tq*as*4` B 恒 32 B 对齐 | `as = al64`（`al` 一直是 64 的倍数，L4819 `as = (al>0u)?(int32_t)al:256`）⇒ `as*4 = 256·m` B ⇒ 每个槽基址是 **256 B** 的整数倍 | `as ∈ {64,128,…,4096} × nb=2..16 × pcap∈{2048,4096}` 共 **218 组合法组**，违约 **0** |
| 批首 `Duplicate` 长度 `w = nb*as` lane 是整 32 B | `w % 8 == 0`（`as % 64 == 0`）⇒ `w*4 % 32 == 0` | 同上 |
| `GatherMask` 写 `nh ≤ al ≤ as` 个 lane，绝不跨槽 | `nh` = 掩码 `msk[(tq*as)/32]` 在 `al` lane 内的置位数 ≤ `al`；`al ≤ as` | 同上（另有 §5 实测 `nhx ≤ nh` 的分布） |
| qsArm 窗 `pad8 = ceil8(nhx) ≤ as` | `nhx ≤ nh ≤ al ≤ as`，`as % 8 == 0` ⇒ `ceil8(nhx) ≤ as` | 同上（`pad8 > as` 违约 0） |
| **没有新增任何 GM 写** | `pCN` 仍是父包逐查询标量存；`o1` 仍是父包批尾 `DataCopyPad`（`kk8*8` B/行，未动） | 静态 diff 可查 |

> **父包已验证的口径**（不重复踩坑）：`GlobalTensor` 起始地址**无** 32 B 约束；真陷阱是 `DataCopyPad` 的 `blockCount>1` + `PaddingMode::Normal`
> 会给**每个 block** 补齐到 32 B ⇒ 必须 `blockCount=1` 连续 `blockLen`（见 `build/cb01/usprep/DMADP_AUDIT.md` §1/§3）。本包**没有**新增 `DataCopyPad`。

---

## 5. 判题拓扑（`bn=40`）A/B + 机制触发计数 —— **本包的真正产出**

仪器：`build/v2195_verify.py`（40 线程真 `SyncAll`、逐查询分区 `q0 = m·bid/40`、每包落盘 `2·M·K` 个 int64 **逐字节**比对），
两包都在 `bn=40` 下跑同一份输入、同一随机种子：

### 5.1 A/B：30 个用例**全部逐字节相同**

```
c3j-f16 / c3-f16-r04/r06/r08/r20 / c3-f16-m512 / c3j-f32 / c3-f32-r06 / c3-d3-f32 / c3-d3-f16 / c3-d3-r06
c4j-k32 / c4j-k64 / c4j-f16 / c4-same
c5j-k64 / c5-f32-k64 / c5-f16-k64
c6-k32 / c6-k20 / c6-k20-n4k / c6-k32f16
c4j-k64-r006 / c4j-k64-r02 / c4j-k32-r006 / c4j-k64-r0 / c4j-k64-n8k
c5j-f16-k64-r006 / c5j-f16-k64-r02 / c3j-f16-r006 / c3j-f16-r02
⇒ IDENTICAL 30/30；每包 ok=40（`r=0` 那条两侧同为 ok=0、输出亦逐字节相同）；Σqn == m 逐条成立
```

**这是唯一变量「不破坏语义」的硬证据**：30 个用例覆盖 fp32/fp16 × D=2/D=3 × k∈{20,32,64} × `ignSame` 0/1 ×
稀疏/稠密/空命中/`r=0` × 小网格回归，两包输出**一个字节都没差**。

### 5.2 机制触发计数（`qTailB` 真执行了多少次）

插桩：`MechHook(21, qTailB?1:0)` + `MechHook(22, qTailB?nb:0)`（本包专用，落在 `uint64_t nhb[16];` 之前）。

| 用例 | `qTailB` 批数 | 其中查询数 | A/B |
|---|---:|---:|---|
| `c4j-k64-r02`（稠密） | **10 911** | **24 524** | IDENTICAL |
| `c3-f16-r20` / `c3j-f16-r02`（稠密） | 391 / 391 | 792 / 792 | IDENTICAL |
| `c6-k32` | 4 | 47 | IDENTICAL |
| `c3-f32-r06` | 2 | 5 | IDENTICAL |
| `c4j-k32-r006` | 2 | 27 | IDENTICAL |
| **`c4j-k32` / `c4j-k64` / `c4j-f16` / `c4-same`** | **0** | **0** | IDENTICAL |
| **`c5j-k64` / `c5-f32-k64` / `c5-f16-k64`** | **0** | **0** | IDENTICAL |
| `c3j-f16` / `c3-f16-r04..r08` / `c3-d3-*` / `c6-k20*` | 0 | 0 | IDENTICAL |
| 合计 | **11 701** | **26 187** | 30/30 IDENTICAL |

⇒ 新路径**确实执行过**（不是「绿了但没跑」，AGENTS §9 ⑳ 的第二个坑），而且它在稠密档上跑了 **2.6 万条查询**仍逐字节一致。

### 5.3 但 c4/c5 是 **0 触发** —— 派单前提与实测相反

另一次 `bn=40` 全量插桩（`build/v2195_diag.py`，全部 `ok=40`）给出了臂的真实覆盖率：

| 用例 | spOK 批 | 其中 `nb≥2` | spOK 查询 | **`!spOK` 批** | gather 次数 | `pCN` 写 | `nhx > kk8` | 命中/查询 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `c4j-k64` | 4 270 | 4 215 | **22 271** | **1** | 22 271 | 22 271 | 22 270 | **≈242** |
| `c4-same` | 3 688 | 3 647 | 16 383 | **1** | 16 383 | 16 383 | 16 383 | — |
| `c5-f32-k64` | 2 989 | 1 951 | **5 111** | **9** | 5 111 | 5 111 | 0 | ≈31 |
| `c3j-f16` | 317 | 276 | 1 247 | 5 | 1 247 | 1 247 | 1 246 | ≈193 |
| `c6-k32` | 379 | 357 | 4 042 | 11 | 4 042 | 4 042 | 3 829 | ≈48 |

- c4/c5 的查询 **99.99 % 走 `spOK` 臂**（`c4j-k64`：22 271 条查询里 `!spOK` 只有 **1 批**；`c5`：9 批 ≈ 十余条）。
- `spOK` 臂**早在 v2091 就已经批化**（批首 `Duplicate(u.dd,-1.0f,w)` + `nb` 次连发 + 一次 `PIPE_ALL` + 批尾一次 `Cast`），
  本包描述的那种「逐查询 `Duplicate`/`GatherMask`/`PIPE_ALL` 三连」**只存在于 `!spOK` 臂**。
- `qsArm`（96-lane 小排序）对 c4 结构性不可能：`ignSame=1 ⇒ qsWant ≡ false`。

⇒ **派单里的「c4 418 µs / c5 195 µs 可分解出 45~54 / 8~10 µs 的串行尾」在臂归属上就落空了**：
这两个 shape 的主循环不在被改的那条臂里。本包的实测（30 用例逐字节 + 触发计数）是这一判断的证据，不是推测。

### 5.4 即便假设其成立，收益也在发炮线下

按 `OPLAW.md`（一条依赖链向量 op = `max(73 cycle, lanes×0.036)`）重算 `spOK` 臂的**残余**逐查询尾：
`1 × Cast`（73 cyc）+ `pCN` 标量存 + 512 B DMA 发起 + 2 次 `qif.GetValue` ≈ **2 个串行 op ≈ 146 cyc ≈ 81 ns/查询**
⇒ c4 45 µs（−10.8 %）/ c5 10.4 µs（−5.3 %）。**这确实能对上派单的 45~54 / 8~10 µs**，但它只说明「派单把 `spOK` 的残余尾
算到了 `!spOK` 的账上」；而按 AGENTS §0.2 的边际表（c4 每 1 % ⇒ 0.009 均分、c5 0.016），
−10.8 % c4 + −5.3 % c5 ⇒ **≈ +0.10~0.19 均分**，仍远低于「预期 > +0.5 才发炮」的门槛。

---

## 6. 预期增益与预登记判据

- **预期均分增益：`0.000`（`[UNVERIFIED]`）** —— 理由不是「实现没做」，而是 **c4/c5 结构上不进这条臂**（§5.3），
  c3/c6 在判题口径下进臂的查询量是**零星**（本地稠密 fixture 才 792 / 47 条，判题数据比本地稀疏，只会更少）。
- **预登记判据（若仍要发这一炮）**：
  - 兑现：判题机 `c4 ≤ 371 µs`（−11 %）**且** `c5 ≤ 185 µs`（−5 %）；
  - 反证：`c4 ≥ 414 µs` 且 `c5 ≥ 193 µs`（±1 % 噪声内）⇒ 判为「未兑现」，与本 NOTES §5 的臂归属结论一致；
  - **任一格 WA / RE** ⇒ 立刻回滚（本包不动 GM 写域、不动 `pCN`、不动 `o0/o1`，理论上无新失败面）。
- **发炮判定：不发。** 依据 AGENTS §0.6「预期均分增益 > +0.5 才发」，本包预期 0.000（上限 +0.1），
  且本机 `check_scope` 因**仓库既有状态**恒 FAIL（§8），没有可提交的干净交付面。

---

## 7. 未证项 / 已知盲点（逐条写明，不许当已验证）

1. **`qsArm` 消费路径 × `qTailB` 的组合未被「证明」执行过。** 本地能进 `qTailB` 的用例里，
   `qsArm && nhx<=96` 的消费分支在哪些批上真跑，本包没有单独插桩区分（槽 21/22 已用完）。
   结构上它与父包逐字同构（只换源槽），且 `pad8 ≤ as` 已证（§4），但**「与父包相同的分支被同样的输入选到」这件事只有 A/B 逐字节背书，没有计数背书**。`[UNVERIFIED]`
2. **判题形状的臂归属未测。** 本地 fixture 的命中率 ≈242/查询（c4，远高于 k=64），判题数据是稀疏的（AGENTS §0.6：10~20 %）
   ⇒ 判题 c4/c5 更可能 **也** 走 `spOK`（`spOK` 是「池装得下」的判据，不是命中率判据），但**没有真机插桩证据**。`[UNVERIFIED]`
3. **`r=0` 用例两侧 `ok=0`。** 这是内核在 `r==0` 时整批提前返回的既有行为（父包同），A/B 输出一致；不是本包引入。
4. **本机门禁的能力边界**：hostsim/shim **无排序模型、无 32 B 规则、无 AICore 无符号↔浮点检查、无周期模型**，
   对「没打桩的 API」也没有编译校验力 ⇒ 本 NOTES 里所有时间/收益都是**推理值**，不是实测。
5. **`nhx ≈ 242 ≫ kk8=64`（c4）** 意味着「一次批尾 `Cast(rw, u.hits, nb*kk8)`」这种更彻底的批化在 c4 上**不可行**
   （需要先把掩码截到第 kk 个置位，≈70 cycle/查询的位扫描比它省下的 73 cycle 更贵）⇒ 这条路已在本包内被否，别再派。

---

## 8. 本机 `check_scope.py --check` 的状态（**与本次改动无关**）

```
[FAIL] 分支变了：overnight/radius-overnight-1121 -> main
[FAIL] 受控文件被改：AGENTS.md / README.md / 2_roxy/TRANSCRIPT.md / build/_tmp_probe.py …（60 条列出的 + 21 178 条被截断）
RESULT: FAIL —— 越界或改了既有源码，整份交付退回。
```

- **一条 `[FAIL]` 都没有指向本包**：`ops/radius/v2195-c4-batchtail/**` 与 `build/v2195_verify.py` 在输出里只出现在 `[INFO] 新增：…` 列表里。
- 反证「不是本包引起的」：`AGENTS.md`、`README.md`、`2_roxy/TRANSCRIPT.md` 这些**本会话一个字节都没碰**的文件同样被判「受控文件被改」，
  根因是**工作树在 `main` 而清单基线是 `overnight/radius-overnight-1121`** ⇒ 21 238 条既有差异。这是会话开始前就存在的状态。
- 同样被此事牵连的是**常设门禁 `build/_suite_vec.py v2195-c4-batchtail`**：它的 **B 列 shim 缺 `HardEvent::MTE2_S` 与 `MrgSortSrcList`**，
  在 **父包 v2192 上 rc 完全相同**（逐字同一条报错）⇒ 该门禁对 v2188+ 这一代包**已经失效**，不是本包引入。
  ⇒ 语义门禁改用 `build/v2195_verify.py`（同源 hostsim、双包对拍、30 用例逐字节）。

---

## 9. 复现命令（全部只读本包 + 父包，不写既有文件）

```powershell
cd D:\cann_gcc_2026_mfg
# 静态门（体积/md5/CRLF/hunk 位置/守恒/禁用 API/32 B 穷举）
python -X utf8 -B build/v2195_verify.py --static
# 判题拓扑 bn=40 双包 A/B + 机制触发计数（约 7 min）
python -X utf8 -B build/v2195_verify.py --ab
# 单用例
python -X utf8 -B build/v2195_verify.py --ab c4j-k64
# 臂归属插桩（§5.3 那张表的来源）
python -X utf8 -B build/v2195_diag.py
```

产物：`build/v2195_verify_out/`（30 用例 × 2 包 dump、`_kern_v2195_mech.cpp` 打桩后的 TU）。

---

## 10. 台账

| 项 | 值 |
|---|---|
| 本包 sid | **未发** |
| 前序包 sid | 父包 `v2192-ms-tail3del` = T69 那发（8/8 Pass，38.92） |
| 是否提交平台 | **未提交**（`cannjudge submit` 未调用） |
| 是否改既有包 / git 写操作 | **均无**（只新建 `ops/radius/v2195-c4-batchtail/` 与 `build/v2195_verify.py` 等新文件） |
| 一句话结论 | 「c4/c5 的逐查询串行尾」**不在 `!spOK` 臂**，本包把该臂批化了（30 用例逐字节一致、触发 26 187 条查询），但**对 c4/c5 收益为 0**，**不发炮** |
