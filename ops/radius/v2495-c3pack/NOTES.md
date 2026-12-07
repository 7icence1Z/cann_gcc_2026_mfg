# v2495-c3pack —— c3 的 fp16 双点打包（半精度前筛 + 精确 fp32 复核）

## 0. 第 4 项先答：参考实现算 `d2` 用 fp16 还是升到 fp32？

**升到 fp32，逐位用 fp32 算。** 依据（逐处核过）：
`tools/radius_ref.py:15-17` —— `d2` 以 `float32` 累加、`t = x[dd] - y[dd]` 是 fp32 减法、`d2 += t*t` 是 fp32 乘加，
命中判据 `d2 <= r*r` 全是 fp32；`:83-88` 明确把 fp16 输入**加宽到 fp32** 再进主循环（vector 路 `:693-698`、
标量路 `:759-762` / `:808-811` 同一套）；`:1824-1851` 是 fp16 量化边界的专门用例，同样在 fp32 域判。
内核侧同构：`op_kernel/radius.cpp:1031` `Cast(raw, rawH, CAST_NONE, al*DD)`、以及 `RadiusVecGateScanHalf`
（`:651`）也是先 `Cast` 到 fp32 再算。

⇒ **半精度 `d2` 不可能与 golden 逐位相同**（half 的 RNE 与 fp32 的舍入不同，末位会翻）。
而 `RadiusGridScan<2,true>`（c3 的唯一真身，见 §1）拿 `CompareScalar` 的掩码**直接**当命中集
（无二次复核）⇒ **直接在半精度上算 `d2` 会改命中集 ⇒ 有 WA 风险，不许做**。

⇒ 唯一合规形态 = **保守前筛 + 精确复核**：
半精度 `d2h` 只决定"候选"，候选再逐点用 fp32 重算 `d2` 判命中（复用本仓判题在跑的
`RadiusBandHit` 的"确定命中带/不确定带"结构）。这样命中集与"全 fp32"**逐位相同**。

## 1. 血统与真身

- 基线包：`ops/radius/v2474-t4tab`，`op_kernel/radius.cpp` md5
  `32694787deb8caa92c9d4a453742e316`、341 346 B、6 112 行、LF（CRLF 0）。
- 本包：`op_kernel/radius.cpp` md5 `24e4be0a8cc35e4c5a11cade25cd75c1`、347 042 B、6 192 行、
  LF（`\r\n` = 0、控制字符 0、U+FFFD 0）。**+5 696 B，远在 390 000 B 上限内。**
- **c3 的真身是 `RadiusGridScan<2,true>`，不是 `RadiusTile4Scan`** —— 沿用
  `build/c3gs/REPORT.md` 的三路证据（host `csr_shaped` 需 `m>=512` 而 `m=346` ⇒ `USE_CSR=0`；
  `v2102-c3-csr-unlock` 判题 c3 读数不变；路由 `RadiusRunRange` 的 fp16 支到 `RadiusGridScan<DD,true>`）。
  ⚠️ 基线包自己的 `NOTES.md` 写的 `RadiusTile4Scan<2,true>` **与本仓 `build/c3gs/REPORT.md` 冲突，以 c3gs 为准**
  （Tile4 的 `kk > 32` 直接 `return false`，c3 的 `k=64` 进不去）。

## 2. 唯一变量（具体到文件与行）

`op_kernel/radius.cpp` 的 `RadiusGridScan<DD,FP16>` 内部，**只对 `FP16 && DD==2` 且满足 §3 门的一格**，
把每（查询, 块）的 `d2` 五连算 + 比较从 fp32 换成 **fp16 双点打包 + fp32 复核**。改动点：

| 位置 | 内容 |
|---|---|
| **L79-89** | 新增能力自检 `RadiusHalfCmp` / `RadiusHalfFast`（`CompareScalar` 是否有 half 重载）|
| **L196-224** | 新增两个 `template <typename HT>` 壳：`RadiusHalfPlane`（fp32→fp16 平面）、`RadiusHalfChain`（5 条 half 向量 op + half `CompareScalar`）|
| **L869-873** | `hpOK0` / `hpR2S`（前筛阈值）/ `hpLoBits`（确定命中带）|
| **L924-928** | 半平面 `c0h/c1h/d2h/tth` 的**零新增 UB** 别名 + `d2i`（`RadiusBandHit` 的 32 位视图）|
| **L1143-1150** | 每块一次：`Cast(c0→c0h)`、`Cast(c1→c1h)`（被 `nq` 条查询摊薄）|
| **L1161-1176** | `if (hpOK) 半精度链 else 原 fp32 链`（原链**逐字保留**）|
| **L1212-1223** | 逐候选复核：三处 `(!hpOK) \|\| RadiusBandHit<DD>(...)`（原 `RadiusPut2` 前加一道门）|

**其它格一律走老路**：门是 `FP16 && DD==2 && !a.seg && !a.ignSame && !segGate && a.r2∈[1e-4, 6e4]`。
fp32 格（c1/c2/c4/c6）在编译期折死（`FP16` 是模板参）；`D=3` 的 c5/c7 折死（`DD==2`）；
多批的 c2/c8 被 `!a.seg` 排除 ⇒ **c8 也走老路**。

**为什么换族能真的省一半**：一次向量 repeat 处理 256 B ⇒ fp32 **64** 个 lane、fp16 **128** 个 lane。
c3 的机身就是 6 条 op × `al≈2048` lane = 6×32 = **192 repeat/(查询,块)**（`build/c3gs/REPORT.md` §2 实测
5.98 cycle/repeat、0.536 cycle/(点·查询)）。半精度下同一条链 = 5×16 + 16 = **96 repeat** ⇒ 机身腰斩。

**精度契约（为什么前筛是保守的、为什么复核是精确的）**
- 误差上界：`t0=c0-y0`、`t1=c1-y1` 各一次 half 减法，两个平方各一次 half 乘法，一次 half 加法
  ⇒ `d2h = d2·(1+ε)`，`|ε| ≤ 3·2^-11 ≈ 1.5e-3`（half 的机器 ε = 2^-11 = 4.88e-4，RNE）。
- 前筛阈值 `hpR2S = r²·1.01 + 1e-6`（+1 %，留 6.7× 余量）⇒ `d2 ≤ r²` 的点**必**满足 `d2h ≤ hpR2S`
  （不会漏），且只多出约 1 % 的候选（二维球内 `d2` 相对带宽 δ 对应点数比例 ≈ δ）。
- 确定命中带 `hpLoBits = F16bits(r²·0.98)`（−2 %，与 Tile4 的 `v2047` 同值）：`d2h` 的**位型**
  ≤ 该位型的点，其真 `d2 ≤ r²·0.98·1.0015 < r²` ⇒ 直接判命中，不必重算。
- 不确定带内的点：`RadiusBandHit` 用 `c0/c1`（**fp32 平面**，不是半平面）重算
  `a0*a0 + a1*a1 <= r²` —— 与 `RadiusDist2<DD,true>` 的 fp16 支逐字同构，也与 golden 的
  "两次 fp32 乘 + 一次 fp32 加" 同舍入顺序 ⇒ **命中集逐位相同**。
- 溢出/下溢兜底：`Cast` 把 `GRID_FAR=1e30` 的毒值变成 half `+inf` ⇒ `d2h=+inf` 的位型 0x7C00 >
  `hpLoBits`（`r² ≤ 6e4` 时 ≤ 0x7BFF）⇒ 走精确复核 ⇒ 判不中，**与毒值语义一致**；
  `r² < 1e-4` 或 `r² > 6e4` 时**整格回老路**（前者防 half 次正规精度塌陷，后者防 `r²·1.01` 在 half 里溢出成 inf
  导致掩码全 1、候选=全部点）。
- 首 K 语义：掩码是按点号升序的，复核只**删**候选、不重排 ⇒ 第 K 个命中的仍是同一个点。

## 3. UB 预算（零新增）

`c0h/c1h` 借 `rawH`（`oRAWH`，`NB*DD` half = 8 KB，`Cast(raw,rawH,...)` 之后 `rawH` 再没人读）；
`d2h` 借 `d2`（`oD2`，8 KB 的 fp32 平面，hp 路上不写）；`tth` 借 `tt`（`oTT`，8 KB，hp 路上不写；
⚠️ `sel` 与 `tt` 同址，但 `tth` 在 `CompareScalar` 之前已被 `Add` 消费，`GatherMask` 才写 `sel`，**顺序安全**）。
⇒ `cur` / `ubEnd` / `wEnd` 与基线同值，`ubEnd > 188 KiB ⇒ return false` 的静默改道**不可能被本包触发**，
`NB`、`QM`、`blockDim`、`Tb`、`pcap` 一个都没动。

## 4. 门禁（本机，2026-12-04 23:5x）

| 门 | 结果 |
|---|---|
| `python -B build\v2202_suite\run_suite.py v2495-c3pack` | **34/34 PASS**，`RESULT: PASS`（编译 11.75 s）|
| `python -B build\uslean2\harness_uslean32.py v2495-c3pack --bns=40` | **102/102 PASS**；逐核 `ok=40/40`（`big-n4096m28` 为 `28/28`，空核 12 是形状本身）；薄路 `Σnq==m` 全 OK；`RESULT: PASS` |
| `python -B build\real_shape_bn40.py v2495-c3pack` | 3/3 **PASS**，`qsum/m` = `7585/7585`、`15232/15232`、`15232/15232`，逐核 `ok/40` 全满 |
| `python -B build\uslean2\t4probe.py v2495-c3pack --align` | 与基线 **逐字节同**：`ALN x&63=0 y&63=0`、`STAT dc=1323520 get=28526 set=26795 vec=19008`、`golden 整表差=568 逐核 ok=0/40`、`Σnq 覆盖 346/346`（基线同值 ⇒ 这条分支在 k=32 的 fixture 上没被执行，见 §5）|

## 5. 仪器执行计数（**必读：本包的新分支在本机执行 0 次**）

- **新分支执行计数 = 0**（4 道门全部）。原因不是门没开，而是**本机 shim 表达不了 half 算术**：
  `build/research/2dtile/shim2dt.h:74` 的 `struct half { uint16_t bits; };` 没有 `operator+`，
  `build/v2202_suite` 的桩里 `CompareScalar` **只有 `const LocalTensor<float>&` 一个重载**
  ⇒ `RadiusHalfArith<half>::value == false`、`RadiusHalfCmp<half>::value == false`
  ⇒ `RadiusHalfFast<half>::value == false` ⇒ `if constexpr` 里那条链**不实例化**、`hpOK` 恒 false。
  这是**故意**的：它让本机 34/34、102/102 只证明"旧路没被动过"，且 `t4probe` 与基线逐字节同。
- 因此本包在本机的证据只有：① 整文件编译通过（含新 helper 的模板声明）；② 旧路逐位不变（4 门 + t4probe A/B）；
  ③ `bn=40` 下 40 核 `ok=40/40`、`Σnq==m` 无缝分区。
- **真机上的预期执行计数（预登记，待判题机核）**：c3 的 40 核 × 每核 9 条查询 × 每查询 9 个块
  ⇒ `hpOK` 分支每核约 **81** 次、全局约 **3 240** 次（前提：c3 的 `r² ∈ [1e-4, 6e4]`、`!seg`、`!ignSame`、`!segGate`）。
  若判题机 c3 读数**一动不动**（≤ 1 %），第一嫌疑就是 `RadiusHalfFast<half>::value` 在真机为 false
  （即 CANN 的 `CompareScalar` 没有 half 重载 / `half` 没有 `operator+`）⇒ 那时该机制应判"未执行"而不是"无效"。

## 6. 预登记（判题机口径，基线 = c3 **60.930 µs**，`tbest` 30.554，单格 **36.7**）

| c3 读数 | 单格分 | **单格 +a** | **均分 +a/8** | 判据 |
|---|---|---|---|---|
| ≤ **34.77**（榜首） | 75.8 | **+39.1** | **+4.89** | 满分档 |
| ≤ **40** | 60.1 | +23.4 | **+2.92** | 强兑现 |
| ≈ **41.7**（本包预测） | 56.6 | +19.9 | **+2.49** | 预期 |
| ≤ **50** | 45.1 | +8.4 | **+1.06** | 最低兑现线（= 发炮门 +1.0）|
| ≥ 60 或 \|Δ\| ≤ 3 %（≤1.83 µs） | — | ≤0 | ≤0 | **反证：机制没兑现**（此时应查 §5 的执行计数）|

预测依据：机身 47.19 µs（6×32 repeat）→ 5×16+16 = 96 repeat ⇒ 23.6 µs；块级两条 `Cast`
（2×16 repeat ÷ `nq=9` ≈ 3.6 repeat/(查询,块)）≈ +0.9 µs；复核 553 命中/核 × ~10 cycle（确定带只读一个
`d2i` 字 + 位型比较）≈ 3 µs；`t0(40)+prep = 13.738` ⇒ **60.930 − 47.19 + 23.6 + 0.9 + 3 ≈ 41.2 µs**。
⚠️ `|Δ| ≤ 3 %` 在 c3 上本来就不可读（噪声 + 近零改动变体曾读 +1.34/+5.9 µs），所以真正的反证线取 **≥ 60 µs**。

## 7. 最可能的三个错（含反证条件）

1. **真机没有 `CompareScalar` 的 half 重载 / `half` 没有 `operator+`** ⇒ `RadiusHalfFast<half>` 为 false
   ⇒ 自动回老路、零收益、不炸。**反证**：判题 c3 与基线差 ≤ 1 %。**处置**：见 §5，先查执行计数再判机制。
   置信度：中（`Adds/Mul/Add/Cast` 的 half 形态在基线 `RadiusTile4Scan` 里已编译通过，`CompareScalar<half>` 只在文档出现过）。
2. **半精度前筛阈值给窄了（规则级漏判）** ⇒ WA。依据：误差上界 1.5e-3，阈值放宽 1 %（6.7× 余量）；
   但若真机 half 是**截断**而不是 RNE（ε 翻倍到 3e-3、组合上界 9e-3），余量降到 1.1×。
   **反证**：判题 c3 WA / 或本地 half 语义桩（`FPGATE_FLUSH`）下复核数不等于命中数。
   置信度：低（余量 6.7×），但**它是唯一能炸的方向**。
3. **块级 Cast 的摊销前提错了**：我按 `nq=9`（c3 每核 9 条查询）算"2 条 Cast 摊到 1/9"。
   若真机 c3 的 `nq` 被 `QM=512` 切成 1 条/块（即每条查询都重做块 prep），Cast 变成 32 repeat/(查询,块)
   ⇒ 96+32 = 128 repeat，机身只省 1/3（c3 ≈ 52 µs ⇒ +0.7 均分）。
   **反证**：c3 读数落在 50~58 µs 区间（有收益但不到 +1.0）。置信度：低（`nq` 由 `qs1-qs0` 定，
   c3 的 `m=346` 全在一条核上 = 9 条查询，`build/c3gs/REPORT.md` §2 的 84 943 cycle 账也是这么摊的）。

## 8. 冻结/纪律自检

- 只新建了 `ops/radius/v2495-c3pack/` 与 `build/c3pack/`；未改任何既有包/`build/` 脚本/`data/`/`tools/`/`docs/`/`refs/`。
- 未发炮、未 `git`。`workspace[0] ≡ 0` 未动。无 `PRINTF`/`getenv`。无 `unsigned↔float` 强转（新代码只有
  `(uint32_t)(int64_t)` 与 `(int32_t)cnt`）。
- 相邻 UB 读写：`RadiusHalfPlane` 内 `Cast` 后 `PipeBarrier<PIPE_V>()`；`Cast` 块与查询循环之间有屏障；
  `RadiusBandHit` 在 `PipeBarrier<PIPE_ALL>`（读 `sel` 前那道）之后 ⇒ 读 `c0/c1/d2i` 安全。
- 禁止清单逐条未触碰：`blockDim`/`Tb`/`NB`/`NBB`/`pcap`/`QM`/索引表形态/FMA/`MulAddDst`/跨批流水线。
