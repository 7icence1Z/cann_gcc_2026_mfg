# v2485-c3gs —— 命中槽向量落盘（FP16·D=2）

> 血统：**整目录复制** `ops/radius/v2474-t4tab`（c3 = 60.930 µs，sid `6b129fff85ad43bbe0202869`，8/8 Pass）。
> 本包唯一机制变量：**把 c3 路径「逐命中标量取下标 + 逐槽 `SetValue`」改成「整段向量 `Adds` + `Cast(int64)`」**。
> 语言/编码：UTF-8，四文件全 LF（`op_kernel/radius.cpp` 裸 CRLF = **0**）。

## 0. 文件指纹（本包，生成于 2026-12-04 21:5x）

```
op_kernel/radius.cpp          343 154 B  md5 62f9a36246ac2ccbf3b41cba656338b9
op_host/radius.cpp             22 801 B  md5 3a9117f4cbec71b55c9dc38203abcd38   （与 v2474 逐位同）
op_kernel/radius_tiling.h       1 562 B  md5 1036a15004028cf2b3069319c56a7618   （与 v2474 逐位同）
op_kernel/tiling_key_radius.h   3 430 B  md5 afada4ae46bf3485043760dd0bd40bde   （与 v2474 逐位同）
四文件合计 370 947 B < 390 000 B；workspace[0] = 0（host 未动）。
```

基线 `v2474-t4tab/op_kernel/radius.cpp`：341 346 B，md5 `32694787deb8caa92c9d4a453742e316`
（host `3a9117f4cbec71b55c9dc38203abcd38`；只读复制，未改动源包）。

**`_prefire_check.py` 的 A6/A8**：A6 锚点写死在 v2118 行号、A8 硬编码 v2116 血统的 kernel md5
`f215457a977a5f2d7104b04cf551a31f` —— 本包血统是 **v2474**（kernel md5 `3269478…`），两者对不上；
**不伪造该哈希**，故 A8 会报「缺父包 md5」一条。A8 其余三要素（预登记 / `[UNVERIFIED]` / 否定变量记录）已齐。
A6 同命令对基线 `v2474` 也报同样两条 ⇒ 均为陈旧启发式，不是本包引入。

## 1. 唯一变量（文件:行，全部在 `op_kernel/radius.cpp`）

1. **L829–830**：新增 `constexpr int32_t kST = ((FP16 && DD == 2) ? 1 : (DD * 4));`
   —— FP16·D=2 时索引表一项 = **1 个点号**；其余形态仍是旧口径（`DD*4` 字节偏移），c7(D=3)/c2(f32) 逐位不受影响。
2. **L936**：造表步长 `const int32_t st = kST;`（原 `(int32_t)(DD*4)`）。
   c3 的 `ix` 只被 L1113 `GatherMask` 读（L1072 的 `Gather` 在 `if constexpr (DD==2)` 的另一支，本特化不编），
   所以表内容从「字节偏移」改成「点号」不会破坏其它消费者。
3. **L1136–1155**：`!segGate` 且 `!ignSame` 的 c3 分支：
   `Adds(sel, sel, +nbase)`（块内点号→全局点号）→ `Duplicate(mk8, qi)` →
   `Cast(sk.u0[off], q32)` / `Cast(sk.u1[off], sel)`；只写 `nhv = min(nh, kk-cntq)` 个槽。
   `bs==false`、`nhv==0`、或 `nhv > LV_MK/4`（掩码缓冲借用上限）时回退旧标量循环，语义完全同旧。
4. **L1208**：`sk.burst` 落盘前插 `PipeBarrier<PIPE_ALL>()`（向量写 UB → MTE3 读的跨 pipe 依赖）。
5. **L1111–1173 的 8 处 `/ (int32_t)(DD*4)` → `/ (int32_t)kST`**（含 `segGate`/`ignSame` 标量回退）：
   表项单位换了，除法必须同换，否则非 c3 形态会算错点号。
6. **L818–827**：把父包 L1239 的本地门禁 shim `Cast(LocalTensor<int64_t>, LocalTensor<int32_t>)` 前移到
   `RadiusGridScan` 之前（只对 `FPGATE_LAND` 生效；真机用 AscendC 自带重载，v2063 已在真机用过）。

> 一条机制、六处配套，不能拆：只改表步长不换除法会错；只换除法不换表会错；只换落盘不加屏障会读脏。

## 2. 为什么不是已封方向

- **不是 fp16 算术**（`FACTS §64` 附近的封装/精度线）：距离链仍是 fp32，`CompareScalar` 判据、`r2` 都不动 ⇒ 命中集合逐位不变。
- **不是 NB / 块大小**：`v2202`(2048) 与 `v2366`(4096) 判题 c3 `65.039 / 65.113`，块数 9→5 无影响（`build/c3body2_REPORT.md` §3）。
- **不是 CSR**：c3 `m=346 < 512` 过不了 host L104 / kernel L4221；`v2102` 判题 c3 70.629 不动是直接反证。
- **不是 query-tile**（AGENTS §0.2 开线）：那条要重排查询维，改动远大于此；本包只删「每命中一次标量」。
- **不是写端 burst**：`bs` 与 `DataCopyPad` 一字未动，只改 burst 段内怎么填 `u0/u1`。
- 本包删的是**串行操作数**（每命中 1 次 UB 读 + 1 次整数除 + 2 次 UB 写），不是字节数 ⇒ 符合 `FACTS §27`「报账先数串行操作」。
- **否掉**的两条旧解释：NB（2048/4096）对 c3 无效（v2202/v2366 判题实测）、CSR 解锁不是 c3 的路（v2102/m<512）——都不是本包变量。

## 3. 预登记判据（未发，先写死）

c3 基线 **60.930 µs**；判据只看判题机 c3 单格：

| 档 | c3 读数 | 均分增量（c3 单格） | 判定 |
|---|---|---|---|
| **兑现** | **≤ 50.0 µs** | +1.0 左右 | 机制成立 |
| **强兑现** | **≤ 40.0 µs** | +2.6 左右 | 每命中标量确为主因 |
| **反证** | **≥ 58.0 µs** 或 \|Δ\| ≤ 3%（57.9–62.7） | ≈0 | 机制对 c3 无效 |

八格全报（c1/c2/c7/c8 为 20 块，c3/c4/c5/c6 为 40 块）。c3 与 c6 是**不同臂**（c6 走 CSR），
若 c3 动而 c6 不动 ⇒ 隔离成功；若 c6 也大动 ⇒ 先查窗口/新代码体积税，别把 c6 的位移算进本包收益。

## 4. 门禁（本机，逐条）

| 门 | 命令 | 结果 |
|---|---|---|
| 语义套件 | `python -B build\v2202_suite\run_suite.py v2485-c3gs` | **34/34 PASS**，`RESULT: PASS` |
| 判题拓扑 | `python -B build\uslean2\harness_uslean32.py v2485-c3gs --bns=40` | **102/102 PASS**，`Σnq==m`、逐核 `ok=B/B` |
| 真形状 | `python -B build\real_shape_bn40.py v2485-c3gs` | **全部 PASS**（c4/c6 三例，40/40） |
| 预检 | `python -B build\_prefire_check.py v2485-c3gs` | A1 370 947 B ✓ / A2 全 LF ✓ / A4 workspace=0 ✓；A6、A8 见下 |

**⚠️ 新分支的本机覆盖（AGENTS §9-⑳）**：正式 34 例里**没有**一例命中 `RadiusGridScan<2,true>` 的 c3 形态
（`c3-d2k64-f16` n=4097 ⇒ `wide_axis=0` ⇒ `SMALL_US=1` 走 SmallDirect；`csr-c3-*` m=512 ⇒ 走 CSR）。
为此另建探针（**新脚本，不是常设门禁**）`build/v2202_suite/run_c3gs.py`，只跑两例：
`n=16385/m=33/k=64/f16/bn∈{1,40}` 与 `n=40961/m=33/.../bn=40` ⇒ 逐字节 **3/3 PASS**，
且同形基线 `v2474-t4tab` 也 3/3 PASS（说明该形状确实落在 GridScan 而非 SmallDirect/CSR；`csr=0`）。
**插桩执行计数：未插桩 = 0 次计数**（不伪造）。静态条件：`bs` 成立（`nslot=33·64=2112≤4096`、`sbase·8%32=0`、`nslot·8%32=0`、`o0 32B 对齐`）
⇒ 每个未满 K 的（查询,块）都进新分支；探针里稠密 `r=6.0` 每查询第 0 块即满 K ⇒ **推断**执行 33 次/核（bn=1）、33 核×1 次（bn=40），**不是实测计数**。

**A6 ERR 说明**：`_prefire_check.py` 的锚点写死在 v2118 行号（本包因新增 ~30 行而偏移，报 `4323/4557`；
同命令对基线 `v2474` 报 `4293/4528`，**同样 FAIL**）⇒ A6 是父包继承的陈旧启发式，不是本包引入。
**A8 ERR 说明**：本 NOTES 已补 md5、`[UNVERIFIED]`、否定边界（见 §5/§6），重跑 A8 应消失；A6 仍会报。

## 5. 我自己最可能错的三点 + 反证条件

1. **`Cast(int64←int32)` 在真机能编过**（本地靠 `FPGATE_LAND` shim）。
   反证：判题机 Compile Error。依据是 v2063 的 L2061–2063 已在真机用过同一重载；若这版 CANN 不认 `CAST_NONE` 的 int64 目的类型，改 `RoundMode::CAST_ROUND` 或退回标量。
2. **`bs` 在判题 c3 上成立**（否则新分支一次不跑，读数应落在「反证」档）。
   反证：c3 ≥58 µs 或不动。注意 `wOK` 依赖 UB 余量，本包**没有新增 UB**（`q32` 借 `mk8`），布局不变。
3. **每命中标量的真实单价 ≥30 cycle**（否则收益 <3%，落在反证档）。
   反证：c3 ≥58 µs。若机制正确但收益只有 3–10%，说明 UB 标量价远低于 7.4×4+除法 的估计——
   下一炮应直接把 `Writeback` 前的 `qct/qfl` 标量也向量化，或按 `m*k/bn` 反解真实价。

**[UNVERIFIED]**：本包所有时间收益均为 0（未发）；「每命中 30–50 cycle、c3 可省 9–15 µs」是
`FACTS §23`（UB 标量 7.4 cycle）+ 整数除法估的**模型账**，不是实测。

## 6. 否定边界（不许外推）

- 只覆盖 **FP16 ∧ D=2 ∧ `!ignSame` ∧ `bs`** 的 GridScan 分支；`ignSame=1`、`!bs`、D=3、f32 全部走旧标量路，**无收益也无回归**。
- 不改变候选顺序/命中集合；`nhv` 截断仍是「块内 lane 序 + 块序」的 first-K，与旧逐命中循环同序。
- 不解决 c3 的**每 lane-op 单价**（`build/c3body2_REPORT.md` 的 0.078–0.100 vs 0.035）；若 c3 只掉到 ~55 µs，说明机身价才是主项，本包只是把 18% 的每命中项削掉。

## 7. 后续（本包不做）

1. 每查询 2 次 `a.y` GM 标量读（L996–997）→ 段前一次 `DataCopy` 成向量（≈1.3k cycle/核，0.7 µs）。
2. `qct/qfl` 的每查询标量读写 → 用 int32 向量段批量维护。
3. 查询维 tile（AGENTS §0.2 开线）才是打 0.100→0.035 的正路；本包只清掉命中级串行项。
4. 删 L1116/L1120 重复屏障（≈0.045 µs，单独不值一发）。
