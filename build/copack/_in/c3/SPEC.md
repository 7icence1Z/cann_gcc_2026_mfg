# SPEC · c3 臂 —— 半精度前筛链 + 点块宽 4096

> 交付给 `ops/radius/v2587-copack`。本目录只有两件：
> `radius.cpp`（= `ops/radius/v2583-c3beat/op_kernel/radius.cpp` 逐字节副本）与本文件。
> **本臂没有判题读数**，下文的"预期"一律是 `[UNVERIFIED]`，凡写"实测"的地方都是本地 fixture（hostsim）读数，
> 它只证**语义与执行路径**，对时间零信息。

---

## 0. 血统与文件指纹

| 项 | 值 |
|---|---|
| 父包 | `ops/radius/v2571-yub`（8/8 Pass，precision 1，均分 38.46） |
| 父包 kernel | `op_kernel/radius.cpp` **366 099 B / 6 417 行** / md5 `c362617b95b74b3378008a34332fb4f86` |
| 本臂 kernel | `op_kernel/radius.cpp` **370 293 B / 6 478 行** / md5 `1aa773fe9f7d6c2c337e4ab6580e05ab` |
| 不再交付的中间包 | `ops/radius/v2583-c3beat/`（保留在盘上，与本目录 kernel 逐字节相同） |
| 另三件 | **未改**：`op_host/radius.cpp` 23 620 B / 320 行 / `b1388428c26c362b432e9d82a2a81a3f`；`op_kernel/radius_tiling.h` 1 562 B / 28 行 / `1036a15004028cf2b3069319c56a7618`；`op_kernel/tiling_key_radius.h` 3 430 B / 57 行 / `afada4ae46bf3485043760dd0bd40bde` |

- 四件合计 **398 905 B**（上限 399 360，余 **455 B**）。**这是本臂单独成包时的余量**；copack 合包后由合包方统一裁。
  本臂相对父包净增 **+4 194 B**，请按这个数预算。
- 文本体检：`CRLF = 0`、裸 `CR = 0`、`U+FFFD = 0`、控制字符 = 0、花括号 `{1405}` vs `}{1405}` 配平（父包 `{1392}`）。
- 全量差分：**159 行、8 个 hunk**（`build/c3beat2/verify.py` 口径，`unified_diff` 上下文 3 行；若用 `-U0` 则是 17 hunk、`+76 / −15` 行），
  全部落在 `RadiusGridScan<DD,FP16>` 内部 + 两处新增模板。父包其余 155 个函数一行未动。

### 0.5 结论先说（如果只读一段）

**机制已实现、语义已对拍、路径已插桩证明真跑；但"−13.3 % ⇒ +0.58 均分"这个账，按本仓已标定的模型 + `v2467` 的判题空读数折算，站不住。**

- 标定模型（`build/c3hunt/REPORT.md` §⑥，四项逐项）给的是 `−7.57 µs ⇒ 58.24`（相对 65.813 基线），
  其**误差带 −7.57 … +8.29 µs** 比收益本身还宽；
- 该模型里的 ③（块级 op 9→5，−0.81）与 ④（`GatherMask` 9→5，−1.40）**已被 `v2467` 的判题读数实测为 0**
  （`NB 2048→4096`，块数 9→5，c3 判题 `63.763 → 64.652`，落在 +1.3 % 窗口漂移内）⇒ 只剩 ①（−8.41）与 ②（+3.05），
  **净 −5.36 µs ⇒ 60.45**（相对 65.813）/ **61.92**（相对本臂父包 67.281）⇒ **+0.33 ~ +0.36 均分**；
- 若 fp16 的向量吞吐不比 fp32 快（按字节收），① 会翻成 **+3.79**，此时净 **+6.84 µs ⇒ 更慢**。

⇒ **预期 0 ~ +0.36 均分，低于 +0.5 发炮线；"兑现档"需要"4096-lane half op 贴 73 cycle 地板"这条硬件事实，
而我们一次都没测到过**（唯一那发 `v2518` 判题 65.315、最可能是门假开静默退回，见 `c3hunt` §⑤）。
**所以：若 copack 本来就要发，c3 这条是"免费附加位"（挣 0 ~ +0.4）；不要为它单独花一发，
更不要把 +0.58 写进任何报账。** 下面 §3–§8 是证据，§10 是预登记与逐档读数口径。

---

## 1. 机制：三件事，缺一即不成立

| # | 机制 | 位置（新文件行号） | 不这么做会怎样 |
|---|---|---|---|
| 1 | **能力门 = `RadiusHalfArith<HT>::value && RadiusHalfCmp<HT>::value`**（**绝不用 `RadiusHalfGather` 作门**） | L77–L87 | 桩 `half` 无算术、`CompareScalar` 只有 `float` 重载，而 `Gather` 在桩里可用 ⇒ 用 Gather 作门**假开**，桩上编不过/真机语义漂 |
| 2 | **点块宽 `NB = 2048 → 4096`**（仅本形状） | L863–L865 | 保留 2048，每查询 9 块，半精度链的块固定成本多付 4 次 |
| 3 | **攒批槽 `wslot = 4096 → 1024`**（仅本形状） | L895–L898 | NB=4096 时 `ubEnd≈163 KB`，再留 2×4096 槽 ⇒ `wEnd > 188 KB` ⇒ `wOK=false` ⇒ **攒批落盘被关**（落盘路径一变，本族明令禁止） |

配套（不是新机制，是**正确性**）：半精度链只是**前筛**（阈值 `hpR2S = r2·1.01 + 1e-6`，比真 `r²` 宽 1%），
命中的候选**必须再过标量精确复核** `RadiusBandHit`（L150–L162，父包已有）：`db ≤ hpLoBits` 直接收，否则用 fp32 的
`(c0-y0)² + (c1-y1)² ≤ r²` 逐点重算。**这一层不能删** —— 删了就是把"1% 宽"当成判据，必然 WA。

---

## 2. 逐行 旧 → 新（8 个 hunk，可直接 review）

### H2.1 L77–L87 —— 新增能力探针（父包 L75 之后）
```cpp
// 旧：无
// 新：
template <typename HT, typename = void> struct RadiusHalfCmp { static constexpr bool value = false; };
template <typename HT> struct RadiusHalfCmp<HT, decltype(void(CompareScalar(
        LocalTensor<uint8_t>(), LocalTensor<HT>(), HT(), CMPMODE::LE, (int32_t)0)))> {
    static constexpr bool value = true;
};
template <typename HT> struct RadiusHalfFast {
    static constexpr bool value = RadiusHalfArith<HT>::value && RadiusHalfCmp<HT>::value;
};
```
`RadiusHalfArith`（L69）与 `RadiusHalfFromBits`/`RadiusHalfFromFloat`（L119/L124）是**父包已有**的，未动。

### H2.2 L164–L189 —— 两个 half 算子壳（父包 L162 之后）
```cpp
// 新：RadiusHalfPlane<V>(dh, sf, cnt)  —— 把 float 平面一次性 Cast 成 half（每块一次，不随查询重复）
//     Cast(dh, sf, RoundMode::CAST_NONE, (int)cnt); PipeBarrier<PIPE_V>();
// 新：RadiusHalfChain<V>(d2h, tth, c0h, c1h, h0, h1, hR, cnt, mk)  —— 6 条 half 算子
//     Adds(d2h, c0h, h0); Mul(d2h,d2h,d2h); Adds(tth, c1h, h1); Mul(tth,tth,tth);
//     Add(d2h, d2h, tth); CompareScalar(mk, d2h, hR, CMPMODE::LE, cnt);
// 两个函数体全包在 `if constexpr (RadiusHalfFast<HT>::value)` 里；else 分支只有 (void) 形参
// ⇒ 桩/无 half 算术的编译器上**一个 half 算术都不实例化**（fail-closed）。
```

### H2.3 L857–L867 —— 形状门 + NB + 两个前筛常量
```cpp
// 旧 L822–823:
- const int64_t NB  = ((DD == 2) && (!FP16) && (a.k < 64)) ? (int64_t)512
-                                                        : (int64_t)GrdChunk<DD>::NB;
  const bool segGate = ((qs1 - qs0) * a.k > (int64_t)4096);
// 新:
+ const bool hpCap  = ((qs1 - qs0) * a.k <= (int64_t)1024);   // 这一 chunk 装得进 1024 槽吗（形状无关）
+ const bool hpShape = FP16 && (DD == 2) && (!a.seg) && (!a.ignSame) && (!segGate) && hpCap &&
+                      (a.r2 > 1.0e-4f) && (a.r2 <= 6.0e4f);
+ const int64_t NB  = hpShape ? (int64_t)4096
+                   : (((DD == 2) && (!FP16) && (a.k < 64)) ? (int64_t)512
+                                                          : (int64_t)GrdChunk<DD>::NB);
+ const float hpR2S = a.r2 * 1.01f + 1.0e-6f;                  // 前筛阈值
+ const uint32_t hpLoBits = RadiusF32ToF16Bits(a.r2 * 0.98f);  // 「确定命中」带（与 Tile4 的 v2047 同值）
```
`segGate` 一行**原样保留**（`> 4096`，不许下调：`v656-sg2k` 把它降到 2048 曾让 c4 Runtime Error）。

### H2.4 L892–L898 —— 攒批槽宽（`WSLOT`/`WCHUNK` → 运行期 `wslot`）
```cpp
- enum { WSLOT = 4096 };  enum { WCHUNK = 4096 };
+ const int64_t wslot = hpShape ? (int64_t)1024 : (int64_t)4096;
  const uint32_t oW0 = (ubEnd + 63u) & ~63u;
- const uint32_t oW1 = oW0 + (uint32_t)(WSLOT * 8);
- const uint32_t wEnd = oW1 + (uint32_t)(WSLOT * 8);
+ const uint32_t oW1 = oW0 + (uint32_t)(wslot * 8);
+ const uint32_t wEnd = oW1 + (uint32_t)(wslot * 8);
```
`WSLOT4`（L1442/L1443，`RadiusTile4Scan` 自己的常量）**未动**。

### H2.5 L918–L923 —— 四个 half 视图，零新增 UB
```cpp
+ LocalTensor<half>    c0h (VECCALC, oRAWH,            NB);
+ LocalTensor<half>    c1h (VECCALC, oRAWH + NB*2,     NB);
+ LocalTensor<half>    d2h (VECCALC, oD2,              NB);
+ LocalTensor<half>    tth (VECCALC, oTT,              NB);
+ LocalTensor<int32_t> d2i (VECCALC, oD2,              NB);   // d2h 的 32 位视图，给 RadiusBandHit 读
```
别名合法性：`c0h/c1h` 借 `rawH`（Cast 之后已死，且下一块必重载）；`d2h` 借 `d2`、`tth` 借 `tt`
（都在 `sel`/`mk` 写入之前用，`d2i` 与 `d2h` 同址、只读）。**所以半精度链的 UB 占用 = 0**，UB 增长全部来自 NB 翻倍。

### H2.6 L1024/L1029/L1030 —— 攒批 sink 跟着 `wslot` 走
```cpp
- bool bs = wOK && (nslot <= (int64_t)WSLOT) && ...
+ bool bs = wOK && (nslot <= wslot) && ...
- sk.u0 = LocalTensor<int64_t>(VECCALC, oW0, (uint32_t)WSLOT);
- sk.u1 = LocalTensor<int64_t>(VECCALC, oW1, (uint32_t)WSLOT);
+ sk.u0 = LocalTensor<int64_t>(VECCALC, oW0, (uint32_t)wslot);
+ sk.u1 = LocalTensor<int64_t>(VECCALC, oW1, (uint32_t)wslot);
```

### H2.7 L1172–L1177 —— 每块降宽一次
```cpp
+ const bool hpOK = hpShape && RadiusHalfFast<half>::value && (al > 0u);
+ if (hpOK) { RadiusHalfPlane<half>(c0h, c0, al); RadiusHalfPlane<half>(c1h, c1, al); }
```

### H2.8 L1191–L1207 —— 链体二选一
```cpp
+ if (hpOK) {
+     RadiusHalfChain<half>(d2h, tth, c0h, c1h, RadiusHalfFromFloat<half>(-yy0),
+                           RadiusHalfFromFloat<half>(-yy1), RadiusHalfFromFloat<half>(hpR2S), al, mk8);
+ } else {
      Adds(d2, c0, -yy0, al);  Mul(d2,d2,d2,al);  Adds(tt, c1, -yy1, al); Mul(tt,tt,tt,al);
      Add(d2, d2, tt, al);                       // （原 8 条 fp32 链，含 DD==3 的第三分量）
      CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al);
+ }
```
fp32 链逐字保留（含 `DD==3` 分支），只在外面多了一层 `else`。

### H2.9 L1238–L1246 —— 三处落盘点加"精确复核"
```cpp
- RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1); ++cntq;
+ if ((!hpOK) || RadiusBandHit<DD>(d2i, c0, c1, hpLoBits, (uint32_t)(g - nbase),
+                                 (uint32_t)(g - nbase), a.r2, yy0, yy1)) {
+     RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1); ++cntq;
+ }
```
三处：两处 `sel2` 双命中（`pr & 0xFFFFFFFF` / `pr >> 32`）、一处 `sel` 长尾。
**`++cntq` 必须在 if 内部** —— 放到外面会让"前筛误报"吃掉一个槽：既不写（留下未初始化 UB/GM），又让 `qct` 偏大
（进而提前触发 `--remain`，整块少扫）。v2583 初版就是这个 bug，已在 `build/c3beat2/fix2.py` 修掉（−28 B）。

### H2.10 L1306–L1309 —— flush 分片长度
```cpp
- for (int64_t f = 0; f < nslot; f += (int64_t)WCHUNK) {
-     const int64_t len = (rem < (int64_t)WCHUNK) ? rem : (int64_t)WCHUNK;
+ for (int64_t f = 0; f < nslot; f += wslot) {
+     const int64_t len = (rem < wslot) ? rem : wslot;
```
`hpCap` 保证 `nslot = nq·k ≤ 1024 = wslot` ⇒ 本形状仍**一次 `DataCopyPad`**，分片语义与父包一致。

---

## 3. `m(c3)` 与「ms 档闸 `(qs1−qs0)·k > 1000`」的查证结果

**结论先说：那道闸在本血统里不存在，所以"`m ≥ 601 ⇒ NB 已经是 4096`⇒ 收益归零"这条击杀判据不成立。**

1. **grep 证据（父包 `v2571-yub` 与机制来源 `v2516-c3beat` 各一遍）**
   ```
   v2571: "> 1000" = 0 处；"1000" 共 9 处 = L91 `rest > 0x1000u`（舍入）、L2230 `a.m<512`（入参界）、
          L4452/L4518/L4523/L4535（CSR 的 `C = 1000`、`cp = 1000` 段数常量）
   v2516: 同样 0 处 "> 1000"，9 处同源
   ```
   ⇒ **没有任何 `(qs1-qs0)*a.k > 1000` 参与 `NB` 的派发**。
2. **`NB` 的真源**：`GrdChunk<DD>::NB = 2048`（父包 L750，**常量**，与 `m`/`n`/`k` 全无关）。
   `op_host/radius.cpp`、`radius_tiling.h`、`tiling_key_radius.h` 里 grep `1000|4096|perCore|NB`，**只命中 host L106
   的入参界 `n >= 4096 && n <= 16777216`**，没有 NB 派发。
   ⇒ 在 `v2571` 血统上，**c3（fp16/D=2）的 `NB` 恒为 2048，无论 `m` 是 346 还是 15 000**。
   （AGENTS §0.3 写的「v663 起 `(qs1-qs0)·a.k > 1000 → 4096`」在本血统里没有落地；那是另一条支线的局部改动。）
3. **`m(c3) = 346` 的三重佐证**
   - 直接仪器：`v2337-shape-ruler-m`（sid `6b115ef085ad43bbe0ac1514`，8/8 Pass）反解，`m_c = 75·Δ_c/Δ_c1`。
   - 块价律：c3 总预算 `67.281 µs × 1.8 GHz = 121 106 cycle/核`；`m=346` 时每核 8.65 查询 × 9 块 = **78 块**
     ⇒ **1 553 cycle/块**，而 dig-ref 的块访问地板是 **≈1 317 cycle/块** ⇒ 一致（残差 236 cycle = 链 + 落盘）。
   - fixture：`bn=40` 下 `Σnq = 346 = m`、`ok = 40/40`（见 §5）。
4. **反证我此前的一个错判**：我曾用"c4/c6 的 0.19 cycle/点"推出 c3 每点应该只要 0.19 ⇒ `m ≈ 1 500`。
   **这个外推错了**：0.19 属于 **cells 臂**（块读被多查询摊薄），而 c3 在 `GridScan` 臂，块价按 **(查询×块)** 计，
   `1317/2048 = 0.64 cycle/点` 与实测 `0.80` 同量级；若 `m ≈ 1 500`，则每块只剩 **359 cycle < 1 317 地板**，
   **物理上不可能**。⇒ `m ≈ 1 500` 只是云端 fixture 常量 `ab24_c3_h_fp16_16384_1500_64` 的名字，不是测量。
5. **对收益的影响**：块数 9→5 确实发生（`m=346` 或 `m=1500` 都一样会从 2048 变 4096），**但块数不是 c3 的价**
   —— 见 §4 的 v2467 死证。所以本臂的收益**不能按块数记账**。

---

## 4. 发射次数与 repeat 数（新旧逐值）

c3 判题形状：`n = 17515`、`al = ⌈17515/64⌉·64 = 17536`、`m = 346`、`k = 64`、`D = 2`、fp16、`bn = 40`。
块数：旧 `NB=2048` ⇒ `⌈17536/2048⌉ = 9`；新 `NB=4096` ⇒ `⌈17536/4096⌉ = 5`。

| 层面 | 旧（fp32 @2048） | 新（half @4096） | 变化 |
|---|---|---|---|
| 每（查询×块）向量指令 | 6 条 | 6 条 | 0 |
| 单指令 repeat（lane/64） | 32 | 64 | +32 |
| 每查询块数 | 9 | 5 | −4 |
| **每查询发射** | **54** | **30** | **−44 %** |
| 每查询 repeat 单元 | 1 728 | 1 920 | +11 % |
| **全 shape 发射**（×346） | **18 684** | **10 380** | **−44 %** |
| 全 shape repeat 单元 | 597 888 | 664 320 | +11 % |
| 链体字节 / lane | 8 op × 4 B = **32 B** | 6 op × 2 B = **12 B** | **×0.375** |
| 有效 lane（含 padding） | 18 432 | 20 480 | +11 % |
| 平面降宽 Cast | 0 | 2/块 × 200 块次 = **400** | 新增 |
| `GatherMask` / 落盘 `DataCopyPad` | 2 + 1 | 2 + 1 | 0 |

**三条互斥的计价读法，只能靠判题机分开 —— 而判题机已经判了一次：**

- **读法 A（按发射/块计价）**：`−8 304 条发射 ⇒ −606 192 cycle / 40 核 = −15 155 cycle/核 ≈ −8.4 µs ⇒ c3 ≈ 58.9 µs`。
- **读法 B（按 lane-字节计价）**：链体 `×0.375 × 1.11 = 0.416` ⇒ 只省链体那一份（链体占比未知，见 §10）。
- **读法 C（按"每 op 固定 73 cycle 地板"计价）**：4096-lane 的 op 与 2048-lane 同价 ⇒ 每查询 `9×6=54` 与 `5×6=30`
  差 24 个"73 cycle" ⇒ 与读法 A 同阶。**这条就是 `c3hunt` 模型里的 ①。**

**`v2467-nb4k-c3`（判题机实测）把 A 与 C 一起打死了**：它把**同一条 fp32 链**的块数从 9 降到 5
（`NB 2048→4096`，发射与 GatherMask 各 −44 %、lane 数不变），c3 判题 **63.763 → 64.652 µs = +1.39 %**，
而同发全表漂移均值 **+1.3 %** ⇒ **块数/发射（含 73-cycle 地板）对 c3 的价格 ≈ 0**。
⇒ 与实测不矛盾的只剩 **读法 B（按 lane 收，fp16 每 lane 半价）**，它对应的正是 `c3hunt` 模型的 ①− 与 ②。

**所以本臂的唯一活杠杆 = "每 lane 32 B → 12 B"**（fp16 是 2 B/lane；910B2 向量单元按字节吞吐 ⇒ fp16 每 lane 半价）。
它值多少，完全取决于**链体在 c3 的 67 µs 里占几成**——这一项本仓从未分离测过（`v637-gmfloor` 的"算术 ≈ 0"
是 µs 四格的读数，c3 没有对应实验）。§10 给出这一项的区间与四档判据；**本臂因此只敢报 0 ~ +0.36 均分**。

---

## 5. `hpShape` 覆盖 / 实际 `NB` / `ok/40` / `Σnq == m`（本地 fixture 插桩，非判题）

fixture：`build/c3beat2/fixture.py`（wrapper 装在 `ab.SIM.extract_core` 上 + `run_suite` 的 `INJ`/`MUTANTS`，内核**逐字节**未改，
每次跑前后重读 md5 校验 `1aa773fe9f7d6c2c337e4ab6580e05ab`）。

c3 判题形状（`c3-judge-shape`：n=17515 / m=346 / k=64 / D=2 / fp16 / bn=40 / `!seg` / `!ignSame`）：

| 计数器 | 读数 | 含义 |
|---|---|---|
| `q_hp` | **1730** = 346 × 5 | 走 half 链的（查询×块）次数 |
| `q_f32` | **0** | 走 fp32 链的（查询×块）次数 |
| `blk_hp` | **200** = 40 × 5 | 执行 `RadiusHalfPlane` 的块次 |
| **`hpShape` 为真的查询 / 总查询** | **346 / 346** | 40/40 核全进；无核回退 |
| **实际 `NB`** | **4096**（`nb4k = 40/40` 核） | 不是 2048 |
| **`ok / 40`** | **40 / 40** | 无核 `return false`/回退 |
| **`Σnq == m`** | **346 == 346** | ✓ |
| 路由 | `csr 0/40`（全拒）、`t4 0/40`（全拒）、`qc 0`、`ubDeclined` | ⇒ **真身 = `RadiusGridScan<2,true>`** |
| `ubEnd` / `wEnd` | 162 624 / 179 008（上限 192 512，余 13 504） | 攒批 sink 仍开（`wOK=true`） |
| 前筛复核 | `rej = 0`、`hput = 115` | 判题密度下无前筛误报，115 个候选全过精确复核 |
| golden | 逐字节相等（含 `(-1,-1)` 空槽、`first-K` 截断、`r=0`） | 语义不变 |

对照用例（同一 fixture，内核未改）：
- `c3-fp-band`（n=17515/m=346/k=64/**r=0.998**，5.5 万点里塞出真误报带）：`rej = 45`、`hput = 70`
  ⇒ **精确复核层是承重的**（删了必 WA，`lobig`/`oldhole` 两个变异体都在此用例上炸）。
- `route-k32-f16`（k=32）：`q_hp = 1730` ⇒ `k=32` 也进 half 链（**本机制不绑 `k≥64`**）。
- `c3-r0-empty`（`r=0`）：`hpShape=false`（`r2 ≤ 1e-4`）⇒ `NB=2048`、`ubEnd=88 640`，与父包一致。
- `c3-bn1-capoff`（`bn=1`）：`q_f32 = 3114`、`q_hp = 0` ⇒ **官方三闸全是 `bn=1`，对这个分支零覆盖**（见 §7 的警告）。
- `c3-m1500-cap`（m=1500）：`csr 40/0` ⇒ CSR 收下 40/40 核、`GridScan` 根本不进 ⇒ `sumnq = 0`
  ⇒ **m 大时本臂是死码**（容器条件见 §9）。
- `reg-c8-f16-by2` / `reg-c2-f32-bx2` / `reg-c3-f32-k64`：`q_hp = 0`、`NB` 仍是 2048/512 ⇒ **未碰的路径一格未动**。

---

## 6. 三闸（`ops/radius/v2583-c3beat`，与本目录 `radius.cpp` 逐字节同一份）

原始日志：`build/c3beat2/g1.log`、`g2.log`、`g3.log`（`cmd /c ... >` 重定向，raw UTF-8）。

| 闸 | 命令 | 结果 |
|---|---|---|
| 1 语义对拍 | `python -X utf8 -B build\v2202_suite\run_suite.py v2583-c3beat` | **`用例 34/34 PASS`**、`单元自检 … PASS`、**`RESULT: PASS`**（编译 32.29 s + 运行 4.31 s，exit 0） |
| 2 判题拓扑 | `python -X utf8 -B build\uslean2\harness_uslean32.py v2583-c3beat --bns=40` | **`用例 102/102 PASS（golden 整表 == + 逐核 ok=B/B + 派生分区无缝 + 薄路 Σnq==m）`**、**`RESULT: PASS`**（9.4 s，exit 0） |
| 3 us4 对拍 | `python -X utf8 -B build\us4verify\run_us4verify.py v2583-c3beat` | **`用例 25/25 PASS`**、`单元自检 … PASS`、**`RESULT: PASS`**（30.49 s + 2.33 s，exit 0） |

**⚠️ 闸 1/3 的 `bn=1` 盲区（重要）**：两闸全用 `bn=1`，此时 `hpCap` 的 `(qs1−qs0)·k` 走单核全量 ⇒ 实测 `q_hp = 0`，
**new 分支一次没跑**。真正有覆盖力的只有闸 2 的 `--bns=40`（判题拓扑）+ 上面的 fixture 插桩计数。
⇒ 若 copack 只保留 `bn=1` 的闸，本臂等于**未验**。

---

## 7. 变异自证（4 个变异体，内核在内存里改、盘上文件不动）

对照：**0 / 11** 用例 WA（11 个用例 = 5 个 c3/hp 形状 + 4 个回归 + 2 个容器边界）。

| 变异体 | 改什么 | 结果 |
|---|---|---|
| `cmple_ge` | half `CompareScalar` 的 `CMPMODE::LE → GE` | **5 / 11 WA**（所有进 half 链的形状），`hput = 0`、`rej = 6 060 075`（槽全 `(-1,-1)`） |
| `lobig` | `RadiusBandHit` 的快路 `db <= loBits` → `db <= 0xFFFFu` | **1 / 11 WA**，只在 `c3-fp-band`：`got(2,5999)` vs `gold(-1,-1)` |
| `oldhole` | 把 `++cntq` 挪回 if **外面**（= v2583 初版 bug） | **1 / 11 WA**，只在 `c3-fp-band`：`q2[s0] got(-1,-1) gold(2,5999)` 且 `q2[s1] got(2,5999) gold(-1,-1)` |
| `celloff` | 复核取址 `g - nbase` → `g - nbase + 1` | **0 / 11 — 没抓住**（诚实报告：±1 lane 的判据在现有 11 个数据集上恰好重合，**这条不是"已证安全"，只是"未证致命"**） |

⇒ `cmple_ge` 证明**门与链真被执行**；`lobig`/`oldhole` 证明**精确复核层是承重的**（删/放宽都炸）；
`celloff` 说明"取址偏移 1 lane"这类错误本 fixture 抓不到，需要更稠密的边界用例才能捕获。

---

## 8. UB 表与 `oW0` 是否移动

`DD=2`、`FP16`、`QM=512`、`NRC_GM_PLANE=0`（父包 L778 的常量）。逐字节重算并与 fixture 读数**完全吻合**：

| 偏移 | 旧 `NB=2048, wslot=4096` | 新 `NB=4096, wslot=1024` | 增量 |
|---|---|---|---|
| `oMK` | 0 | 0 | 0 |
| `oC0` | 320 | 576 | +256 |
| `oC1` | 8 512 | 16 960 | +8 448 |
| `oC2` | 16 704 | 33 344 | +16 640 |
| `oD2` | 16 768 | 33 408 | +16 640 |
| `oTT` | 24 960 | 49 792 | +24 832 |
| `oIX` | 33 152 | 66 176 | +33 024 |
| `oIXB` | 41 344 | 82 560 | +41 216 |
| `oRAW` | 49 536 | 98 944 | +49 408 |
| `oRAWH` | 65 920 | 131 712 | +65 792 |
| `oQY0` | 74 112 | 148 096 | +73 984 |
| `ubEnd` | **88 640** | **162 624** | **+73 984** |
| **`oW0`** | **88 640** | **162 624** | **移动（+73 984）** |
| `oW1` | 121 408 | 170 816 | +49 408 |
| `wEnd` | **154 176** | **179 008** | +24 832 |
| 上限 | 192 512 | 192 512 | 余 **13 504** |

- **`oW0` 移动**（这是必须报的：任何依赖 `oW0` 绝对偏移的臂都会撞）。增长全部来自 NB 翻倍
  （`oC0/oC1/oD2/oTT/oIX/oIXB/oRAW/oRAWH` 各 ×2），**半精度链本身零新增**（视图别名 `oRAWH/oD2/oTT`）。
- `wEnd` 余 13 504 B ⇒ 攒批 sink 仍开（`wOK = true`，`bs` 语义未变）。
- ⚠️ 若 copack 里别的臂也长了 `ubEnd`，这个 13.5 KB 余量会被吃掉；**合包后必须重算 `wEnd ≤ 188 KB`**，
  否则 `wOK=false` ⇒ `bs=false` ⇒ 落盘路径改变 ⇒ 可能 WA（这不是性能问题，是正确性问题）。

---

## 9. 容器条件（本臂在哪些形状上是死码 —— 合包方必读）

`hpShape` 要求**全部**满足：`FP16 && DD==2 && !a.seg && !a.ignSame && !segGate && hpCap && 1e-4 < r2 ≤ 6e4`，
且到场时还必须 `RadiusHalfFast<half>::value && RadiusGridScan` 被选中。可执行的窗：

| 条件 | 值 | 依据 |
|---|---|---|
| fp16 且 D=2、单批、非 `ignore_same_index` | 必须 | 代码门 |
| `m < 512` | 必须（否则 `RadiusGlobalCSR` 先收 40/40 核） | 父包 `RadiusGlobalCSR` **L4399** `if (a.m < (kW ? 1024 : 512)) return false;`，`kW = (k&7)!=0`；c3 的 `k=64` ⇒ 门槛 **512**，m=346 让路 ✓；fixture `c3-m1500-cap` `csr 40/0` |
| `bn == 40` | `RadiusGlobalCSR` 只在判题拓扑下竞争 | 父包 **L4377** `if (a.seg || a.bn != 40) { return false; }` ⇒ `bn=1` 的闸里 CSR 永不进场（路由与判题不同形） |
| 判题实际 `m` | 346 ✓ | §3 |
| `(qs1−qs0)·k ≤ 1024` | 每核 ≤ 16 查询（k=64） | `hpCap`；`bn=40` 时 `al ≈ 17.5 k` ⇒ `m ≲ 640` |
| `k > 32` | `RadiusTile4Scan` 在 `k>32` 才拒；`k≤32` 时它也可能拒（fixture `route-k32-f16` 亦进 GridScan） | fixture |
| `r2 ∈ (1e-4, 6e4]` | 判题 `r` 正常 | 代码门 |

⇒ **c3 这一格（m=346、k=64、n=17515、fp16、单批、bn=40）落在窗内**；c2/c8（`seg`）、c4/c5/c6（fp32 或 cells 臂）、
c1/c7（D=3 或 fp32）**全部在窗外**，`NB`/`wslot`/链体一格未动（fixture 回归用例 `q_hp=0` 已证）。

---

## 10. 预测、四档预登记（**逐字引自 `build/c3hunt/REPORT.md` L225–L232，基线是 65.813 而不是本臂的 67.281**）

| 档 | 判据（同窗口 c3 对照必读） | 结论 |
|---|---|---|
| 兑现 | c3 ≤ 58.3（即 −11.5 % 以上） | 机制成立，值得进主线；+0.50 均分 |
| 部分 | 58.3 < c3 ≤ 60.5 | ①成立、②高于 5/9 折算；本族封顶 ≈ +0.35，**不再追** |
| 反证 | **60.5 < c3 ≤ 63.0** | ①不成立（4096-lane half op 不是 73）⇒ **fp16 宽度族永久关闭** |
| 硬反证 | c3 ≥ 63.0 或 Compile Error 或 WA | 与"同窗口老路"无差 ⇒ **c3 的宽度轴死透，58.0 不可达** |

⚠️ **同窗口父包对照是硬要求**：c3 的同码窗口跨度 3.7 %（§①），单发读数必须配一发同窗口的父包；否则 58.3 与 63.0 分不开。

**这张表的 ①②③④ 是 `c3hunt` 的四项模型**（① 4096-lane half op 贴 73 地板 = −8.41 µs、② 半精度链开销按 5/9 折算 = +3.05、
③ 块级 op 9→5 = −0.81、④ `GatherMask` 9→5 = −1.40，合计 −7.57 ⇒ 58.24，误差带 **−7.57 … +8.29 µs**）。
**本臂对它的唯一修正**：③ 与 ④ 的前提（块数计价）已被 `v2467` 判题实测为 0 ⇒ **把 −2.21 µs 扣掉**，
剩下的 ① + ② 净 **−5.36 µs ⇒ 60.45**（相对 65.813）⇒ 落进"部分"档，`+0.33` 左右；若 ① 按字节收（+3.79），净 **+6.84 µs ⇒ 更慢**。
**这就是 §0.5 的 0 ~ +0.36 的来历。**

四步折算（`score = 100/(1+ln(t/tbest)/ln1.5)`，`tbest(c3) = 30.554`，基线 `67.281 ⇒ 33.934`）：

| 假设 c3 | 比值 | `ln` | `÷0.405465` | `+1` | 单格分 | 单格 Δ | **均分 Δ** |
|---|---|---|---|---|---|---|---|
| 67.281（基线） | 2.20203 | 0.78930 | 1.94665 | 2.94665 | 33.934 | — | — |
| **58.3**（目标） | 1.90810 | 0.64611 | 1.59349 | 2.59349 | **38.558** | **+4.624** | **+0.578** |
| 60.5 | 1.98010 | 0.68315 | 1.68485 | 2.68485 | 37.246 | +3.312 | +0.414 |
| 61.0 | 1.99647 | 0.69138 | 1.70515 | 2.70515 | 36.967 | +3.032 | +0.379 |
| 62.5 | 2.04556 | 0.71567 | 1.76506 | 2.76506 | 36.166 | +2.231 | +0.279 |
| 63.0 | 2.06192 | 0.72364 | 1.78471 | 2.78471 | 35.910 | +1.976 | +0.247 |
| 56.2（乐观端） | 1.83937 | 0.60942 | 1.50302 | 2.50302 | 39.952 | +6.017 | +0.752 |
| 64.652（v2467 读数，参照） | 2.11599 | 0.74952 | 1.84855 | 2.84855 | 35.106 | +1.171 | +0.146 |

⚠️ 基线本身带噪声：c3 的历史重复性 `63.442 ~ 67.689`（±3.1 %）⇒ **±0.14 均分**。所以"−13.3 %"若真的兑现，
单发读数是能分出来的（−9 µs ≫ ±2 µs）；但若只兑现到 61 µs，单发读数与噪声同阶，**判不判兑现要看两发同向**。

---

## 11. 我亲手能杀掉的数（反证清单）

| 被引用的数 | 本臂的查证 | 结论 |
|---|---|---|
| c3 = 67.281 µs | 无判题读数复测，取自父包台账 | **未复测**，只当基线用 |
| `m(c3) = 346` | §3 三重佐证（插桩 + 1317 cycle/块律 + fixture `Σnq`） | 保留；但 `m` 从未在判题机上直读，属推断 |
| **`m ≈ 1 500`** | 我此前的外推 | **撤销**：`m=1500` 要求每块 359 cycle < 1 317 地板 |
| **`(qs1−qs0)·k > 1000 ⇒ NB=4096` 闸** | §3 grep（两包 + host/tiling） | **不存在**；击杀判据不触发 |
| **`c3 判题真身 = RadiusTile4Scan`（v2467 "钉死"）** | fixture 插桩：`t4 0/40` 全拒、`csr 0/40` 全拒、`ub` 接受、`nb4k=40` | **撤销**：真身是 `RadiusGridScan<2,true>`；v2467 的零读数解释为"块价为零"，不是"路由不同" |
| **`NB 2048→4096 对 c3 有益`（−8.8 % 块价账）** | v2467 判题同向对照（+1.39 %，落在 +1.3 % 漂移内） | **撤销**：块数/发射对 c3 价格 ≈ 0 |
| **`58.3 µs（−13.3 %）⇒ +0.58 均分`** | 按标定模型扣掉"实测为 0 的 ③④"后只剩 ①+② = −5.36 µs ⇒ 60.45 ⇒ **+0.33**；且 ① 本身依赖一条从未测到的硬件事实 | **降级为 0 ~ +0.36 均分**（§0.5、§10） |
| **`workspace=0` / 32 B / 禁 `unsigned↔float` / 禁 FMA / 无跨批 / 无距离排序** | 本臂一行未碰（链体只在 `c0/c1` 平面上做 `Adds/Mul/Add`，无 FMA，无 `unsigned→float`） | 保持 |

---

## 12. 给 copack 的三条硬提醒

1. **合包后 `ubEnd`/`wEnd` 必须重算**（§8）：本臂 `wEnd` 只剩 13 504 B 余量；别的臂一长 `ubEnd`，`wOK` 可能翻假。
2. **`oW0` 会移动**（88 640 → 162 624）。任何按绝对偏移复用 `oW0` 之后的空隙的臂，合包时会撞。
3. **闸必须带 `bn=40`**：`bn=1` 下 `hpCap` 让 `q_hp = 0`（fixture 已证），本臂等于未验；
   合包后的验收至少要保留 `harness_uslean32 … --bns=40` 这一闸，并在 `NOTES.md` 里报 `q_hp / blk_hp / ok40 / Σnq==m`。
4. **体积**：本臂 `+4 194 B`，与 `_pkgB` 叠加会**超 1 031 B**（见 §13）。需要时**改用 `radius_lean.cpp`**（同代码、`−1 225 B`），
   它在 `_pkgB` 之上仍留 194 B 余量。

---

## 13. 体积账：本臂能不能塞进 copack（**合包方必读**）

上限 `399 360 B`（= 390 KB，`AGENTS §3 ③`：404 KB 全 8 格编译超时）。非 kernel 三件恒为 `23 620 + 1 562 + 3 430 = 28 612 B`
⇒ **kernel 预算 = 370 748 B**。

| 组合 | kernel | 四件合计 | 判定 |
|---|---|---|---|
| 父包 `v2571-yub`（参照） | 366 099 | 394 711 | 余 4 649 |
| `v2583-c3beat` = 本臂**单独成包**（`radius.cpp`，带注释） | 370 293 | **398 905** | 余 455 ✓ |
| copack 现存的 `_pkgA`（别的臂，+737） | 366 836 | 395 448 | 余 3 912 |
| copack 现存的 `_pkgB`（别的臂，+1 486） | 367 585 | 396 197 | 余 3 163 |
| 本臂 `radius.cpp` + `_pkgA` | 371 030 | 399 642 | **超 282 ✗** |
| 本臂 `radius.cpp` + `_pkgB` | 371 779 | 400 391 | **超 1 031 ✗** |
| **本臂 `radius_lean.cpp` + `_pkgA`** | 369 805 | **398 417** | 余 943 ✓ |
| **本臂 `radius_lean.cpp` + `_pkgB`** | 370 554 | **399 166** | **余 194 ✓** |

⇒ **带注释的 `radius.cpp` 只能单独成包；要进合并包必须换 `radius_lean.cpp`。**

`radius_lean.cpp`（`369 068 B / 6 471 行` / md5 `7841036cc115349ca5b5cbbcdca11dc2`）是
`build/c3beat2/lean.py` 从 `radius.cpp` **机械生成**的：删掉本臂新增的 **7 行纯注释 + 4 处行尾注释**（共 −1 225 B），
脚本内置断言 **`strip_comments(原) == strip_comments(瘦)`**（5 623 条非空代码行逐字节相同）
⇒ **编译器看到的 token 流不变 ⇒ §6 的三闸 PASS 直接继承**（注释只影响诊断行号）。
若要绝对保险，用 lean 版重跑一遍闸 1（`run_suite.py`，编译 ~32 s）即可。

⚠️ 给合包方的两个提醒：
1. `_pkgA`/`_pkgB` 是**别的臂**在 `v2571-yub` 上的合并草稿（`+737 / +1 486`）。本表按 `父包 366 099 + 各自 delta` 算，
   若它们换了底包，这张表要重算；
2. 合包后 `ubEnd` 也要重算（§8 第 3 条）——**体积与 UB 是两笔独立的账，别用一笔的余量去担保另一笔**。
