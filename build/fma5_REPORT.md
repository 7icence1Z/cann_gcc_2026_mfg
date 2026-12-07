# fma5 REPORT —— µs 薄路径平方距离链改 FMA（首个实证炮）

**结论先行**：新包 `ops/radius/v2335-us4-fma` 已完成，**两个本地门禁各 34/34 PASS**，
且用插桩证明**判题 c1 的精确形状真的执行了 80 次 `MulAddDst`**（307 200 lane）。
**精度未测**（本地无法测）——这一炮的唯一产出是把 `AGENTS §0.2`「FMA ⇒ 必 WA」变成**可判**：
判题返回 8 格 `precision_ratio`，任一格 < 1 = 禁令成立，全 1 = 首次证伪。

## 0. 交付物

| 路径 | 说明 |
|---|---|
| `ops/radius/v2335-us4-fma/` | 整目录复制自 `v2323-v2202-best`，只改 `op_kernel/radius.cpp` 两处（距离链 + 本地 shim） |
| `ops/radius/v2335-us4-fma/NOTES.md` | 血统/md5、唯一变量逐字、逐格路由、API 先例、舍入分析、预登记、未确认清单 |
| `build/fma5_probe.py` | **新建探针脚本**：µs TU + `MulAddDst` 执行计数；`--c1` 跑判题 c1 精确形状 |
| `build/fma5_run_suite.log` / `fma5_us_tu.log` / `fma5_probe.log` / `fma5_probe_c1.log` | 门禁原始输出 |

md5：kernel `6c4387b2b496c7750af718932ce9b9d9`（`340 492 B`）；其余 3 文件与血统包逐字节相同
（`3a9117f4…` / `1036a150…` / `afada4ae…`）。4 文件合计 **368 285 B**，CRLF 0 / BOM 无。

## 1. 定位过程（怎么确定 c1 走哪个函数、哪条链）

1. **host 分档**（`op_host/radius.cpp` L64–65）：`wide_axis = (n>=8192)||(m*k>=65536)`，`SMALL_US=!wide_axis`。
   c1 `m=75,k=32,n=2048` ⇒ `m*k=2400` ⇒ `SMALL_US=1`。
2. **`RadiusSmallDirect` 的调用点只有 2 簇**：`RadiusRunRange` L3497 与 `Process` L6061–6065，
   **两簇都在 `if constexpr (SMALL_US)` 里**（L3496 / L5955）⇒ ms 档编译期不实例化。
3. **c1 走 Process 快路**：`fastOK`（L5985 起）要求 `tvBx>=1 / tvSpin==0 / n∈[64,2048] / k∈(0,64] /
   D∈{2,3} / r>0 / r2 有限 / out 64B / x 32B`，c1 全过；`kAli=(k&7)!=0` 为假（k=32）；
   `okEnt && (kAli || (nq<=16 && nq*fk<=1024))` 在 `bn=20, m=75` 下 `nq≈3.75` 成立 ⇒ L6061 `<3,true>(...,entryFull=true)`。
4. **函数内准入闸 L2330–2333**：c1 单批 ⇒ `!a.seg` 真；`n=2048`、`kk=32`、`nq>0`、`entryFull` 跳过 `kk&7`；
   L2340 `kk8==kk` ⇒ 只查 `nq<=16`（✓）。
5. **函数体内唯一一条距离链**：`RadiusSmallDirect` 区间 L2302–2917 内，`Mul(d2,d2,d2` / `Mul(tt,tt,tt` /
   `Add(d2,d2,tt` 的命中**只有** L2634–2645；文件里其它同名链（L127/L529/L670/L1097/L3331…）都在别的函数。
6. 任务书给定 c1 的"算术+比较 = 1.51 µs / 21.2%、8 条 op"与第 5 步的 8 条逐条对上 ⇒ 定位闭合。

## 2. 改了什么（唯一变量）

`op_kernel/radius.cpp` L2612–2626（血统）→ L2625–2645（本包）：

- D=3：`3 Adds + 3 Mul + 2 Add`（8 op，6 屏障）→ `3 Adds + 1 Mul + 2 MulAddDst`（**6 op，4 屏障**）。
- D=2：`2 Adds + 2 Mul + 1 Add`（5 op，3 屏障）→ `2 Adds + 1 Mul + 1 MulAddDst`（**4 op，2 屏障**）。
- 语义：`MulAddDst(dst,s0,s1,count)` = `dst += s0*s1`（单次舍入）。`d2` 的消费者（`CompareScalar(d2 <= r2)`）
  与之后所有阶段**一行未动**。
- 唯一附带变化：两条互不依赖的 `Adds` 合并成一段，省 1 道 `PipeBarrier<PIPE_V>`（每道按 `FACTS` ≈1.04 cycle，可忽略）。
- 新增 `#if defined(FPGATE_LAND)` 的 CPU `MulAddDst`（L1247–1260）——**只为本地 g++ 门禁能编**，真机不定义该宏。

## 3. 门禁读数（逐条，含"不能证明什么"）

| 命令 | 读数 | 鉴别力 |
|---|---|---|
| `run_suite.py v2335-us4-fma` | **34/34 PASS**，`RESULT: PASS`，Sort32>0 的 11 例全过 | **ms key**：改的模板没实例化 ⇒ 只证"别处没写坏" |
| `v2325_us_tu.py v2335-us4-fma` | **34/34 PASS**；末行 `RESULT: FAIL（一次 Sort32 都没跑…）` = 脚本头写明的 µs-key 结构性预期 | **真跑改后代码**的语义门禁 |
| `fma5_probe.py v2335-us4-fma --c1` | `FMA5 mad_calls=80 mad_lanes=307200`，`c1-real-d3k32-f16 b20 PASS` | **c1 精确形状执行了 MAD**（75 查询 ×2 ×2048 lane） |
| `fma5_probe.py v2335-us4-fma` | `c7-d3k8-f16 b40` 前 `mad_calls=80 mad_lanes=192000`；其余 33 例 0 | b40 判题拓扑下也真跑（AGENTS §9⑳） |

⚠️ **本地 shim 故意用两次舍入**（`v = a*b; dst += v`），与改前逐位相同 ⇒ 34/34 **不建模 FMA 的舍入**。
这是设计选择：本地既非判题数据也非判题 golden，硬把它做成单次舍入只会制造假判决。

## 4. 关键发现（必须回报 lead）

**c2 不在这一炮的覆盖范围内。** 血统包 `v2323` 的唯一变量是 `segA=false`（L2327），
它让 `seg ∧ bx>1` 在 L2330 **直接 return false** 落回 `RadiusRunSegVec`。
⇒ 本包的 D=2 分支实际只服务 **c8**（`bx==1` 过 L2330 第一项），c1/c7 吃 D=3 分支。
若 lead 要覆盖 c2，需要另找 `RadiusRunSegVec` 里的距离链、**另开一炮**（不能合并，否则变成第二个变量，
且 c2 现在 6.60 µs 是全仓最低读数）。

## 5. 为什么 ms 四格零影响（逐格）

c3/c4/c5/c6 的 `SMALL_US=0` ⇒ L3496 / L5955 两个 `if constexpr` 分支都被丢弃 ⇒ `RadiusSmallDirect`
不被实例化 ⇒ 函数体（含本次改动）不进 ms TU。这是**编译期结构保证**；本地 ms 门禁 34/34 是必要条件、
**不是** ms 时间不变的实测证据（无同版 CANN 工具链做 .o 比对）。

## 6. 舍入风险量化（预登记的判据）

`d2` 只喂 `CompareScalar(d2 <= r2)`（L2665 / L2677），输出是扫描序前 K 个命中的 `(j, 查询号)`。
⇒ 单次舍入只可能翻转这个布尔。估算：c1 每格 `1.5e5` 次比较，`P(|d2−r2|<1ulp)≈2⁻²³` ⇒ 每格期望 ≈0.018 次翻转；
再乘"落在前 K 命中内"≈0.1 ⇒ **每格 ≈0.2%，三格合计 ≈0.5%** 出 WA 的概率。
所以「全 1」是"**证伪必 WA**"（不是"零风险"），「任一 < 1」是"**首次拿到禁令实测依据**"。

## 7. 没确认的每一条

1. 8 格 `precision_ratio`：本地测不了（判题机专属）。
2. `MulAddDst` 是否真·单次舍入：只有 `refs/others` 的用法先例（`pinv_stable.h` L409 的 4 参 count 重载，
   提交号 1060506 的实物），**无官方逐字文档**。若硬件按 mul+add 实现 ⇒ 零收益零精度变化。
3. c1/c7 预期 −0.3~0.4 µs 是模型账（删 2 op × 1.51/8 µs），**无真机读数**；均分预期 +0.2~+0.4，**低于 +0.5 发炮门**。
4. `MulAddDst` 默认 mask 行为（`isSetMask=true`）是否多一条 `SetMask`：未测，预期 ≤0.05 µs。
5. ms 四格机器码不变：结构推断，未做 .o 级比对。
6. c8 的 `k` 具体值、`tot8<=1024` 是否恒过：无读数。
7. 判题数据命中率（§6 用了 10~20%、K=32 的假设）。
8. 真机 6-op 链的 cadence / I-cache：未测（注释不进二进制，代码净 +2 行）。

## 8. 边界

未改任何既有包 / `build/` 既有脚本 / `tools/` / `docs/` / `refs/` / `data/` / `.secret/` / `AGENTS.md`；
无 `git` 写操作、无 `submit`、无发炮；`sid` = **未发**。
