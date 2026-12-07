# tabslim 炮报 —— 「不造表」这条思想在真机上到底值多少

**结论先说（每一行都有本文件内的实测出处）：**

1. **`v572-scratch-floor` 不可用**：它连编译都过不了（CE），而当时本机门禁是假绿。根因见 §1。
2. **「不造表」的三个字面实现（A/B/C）在代码结构上做不出来**：这张表的两个消费者都是向量原语，必须吃一张**物化在 UB 里的表**。见 §2。
3. 能做的只有「把造表这趟活换成更便宜的等价物」。我做的是**向量版**（`ops/radius/v593-tabvec`）：**真机上四个模板实例全 RE**。见 §4。
4. 于是我用**计时探针**（不是发炮包）把主导钱的数测了出来：**一趟造表 = 2.4~2.7 µs @ n≈1024，单价 4.7~5.3 ns/次 64 位 `SetValue`**（本仓第一次直接标定）。见 §5。
5. 经济结论：**即使造表完全免费，c1 也只值 +0.25 均分**（19.687→17.2），低于 +0.5 发炮门，且小于 µs 级格 ±3 µs 噪声 ⇒ **这条线不值得再投币**。

真机 = devlab `910B3` / `CANN 9.2.1` / 判题同款 `bisheng`；**本炮一次 `cannjudge.py` 都没调**。

---

## §1 为什么 `v572-scratch-floor` 不能上台（复现 + 根因）

### 1.1 CE 根因（一行）

`v572` 在 `op_kernel/radius.cpp:163` 与 `:189` 把 `DataCopyPad` 的第三参写成
`DataCopyPadParams pad{true, 0, 0, 0};` —— **这个类型名在本包里从来没被声明过**，于是 C++ 把它解析成 CANN 自带的
`AscendC::DataCopyPadParams`，而四参重载要的是 `DataCopyPadExtParams<T>`：

```
error: no matching function for call to 'DataCopyPad'
note: candidate ... could not match 'AscendC::DataCopyPadExtParams<T>' against 'AscendC::DataCopyPadParams'
```

基线 `v574-reblood536` 同一处是**对的**：`DataCopyPadExtParams<float> ppp; ppp.isPad = false; ...; DataCopyPad(c0, gx[0], cpp, ppp);`
⇒ 抄这一句就够，`v572` 是手改写错了类型名。

### 1.2 为什么本机门禁当时是绿的（假绿机制）

`build/scratch_floor/shim_compile.h:101` **自己声明了 `struct DataCopyPadParams`**，`:110` 又提供了一个能吃它的四参
`DataCopyPad` 桩；`chk_compile.py` 把真头文件剥掉、只跟这个 shim 编 ⇒ `rc=0`。
**教训**：自写 shim 里出现的类型名，等于替编译器"猜"了一个答案 ⇒ 这类门禁只能验我方逻辑，**不能验 API 名**。

### 1.3 另有两条独立死因（与 CE 无关，即使修好也不能发）

- **语义漂移**：F1 夹具上 `56/51/24` 个元素不一致，且**同一份二进制多次跑给出不同数** ⇒ 非确定性。
- **`n=1025` / `n=4097` 直接 `rc=507035`**：`PickTiling` 里 `cp = n` 未做对齐（此为 `v572` 引入的新 tiling 分支）。

⇒ `v572` 既 CE 又不确定，**零可用性**。它的思想（"别造表"）只有在 §2 的结构约束下才谈得上，而结构约束把 A/B/C 全否了。

---

## §2 A/B/C 三个候选：为什么一个都不能照字面做

这张表（`ix`，`uint32_t[NB]`，`NB=2048`）的消费者只有两处，且都是**向量原语**：

```cpp
// v574-reblood536 L1221-1223
Gather(c0, raw, ix, 0u, nvu);   Gather(c1, raw, ix, 4u, nvu);   if (DD == 3) { Gather(c2, raw, ix, 8u, nvu); }
// v574-reblood536 L1269-1270
GatherMask(sel, ix.ReinterpretCast<int32_t>(), mk8.ReinterpretCast<uint32_t>(), true, nvu, {1, 1, 0, 0}, selv);
// v574-reblood536 L1277 —— 表的内容由此反证：它必须就是"块内下标 × DD*4"的字节偏移
const int64_t g = nbase + (int64_t)(sel.GetValue((uint32_t)r) / (int32_t)(DD * 4));
```

- `Gather(dst, src, idx, srcBaseOffset, count)` 的 `idx` 是**一个 `LocalTensor`**，硬件对每项做 `ShiftRights(offset, 2)`
  取元素号 ⇒ **`nvu` 个字节偏移必须连续物化**；签名里没有「基址+步长」，也没有"按 i 现生成偏移"的替代原语（除 `CreateVecIndex` 本身）。
- `GatherMask` 那处更硬：表既当索引又当输出落点（`sel.GetValue(r)/(DD*4)` 反解命中位置）⇒ 项必须**就是** `t*(DD*4)`。

⇒ **A（只造 64 项 + `base+64k`）**：消费者无法接受"基址+步长"，做不出来。
⇒ **B（不造表，消费者现算）**：唯一合法形态是 `NRC_GM_PLANE` 的 plane `DataCopyPad`（4 B 跨步搬），**真机实测 2~3× 慢**
   （`build/devlab/notes/TABLE_CLOSED.md` §1：D=3 n=1024 `30.36→105.94 µs`）⇒ 已永久关闭。
   把 `Gather` 拆成 32 项一组现算则**lane 数不变**、多出控制开销 ⇒ 净 ≤ 0，且那是改臂结构。
⇒ **C（超过阈值才造）**：阈值门在编译期/运行期都能写，但"不造"的样本仍然需要那张表 ⇒ 退化成"少造一点"，已在 `v373` 做过（`ntab = min(n, NB)`）。

**⇒ 能省的只有"怎么把这张表填进去"。** 这是本炮的全部命题。

---

## §3 我做的包：`ops/radius/v593-tabvec`

血统 `ops/radius/v574-reblood536`（md5 `578A5F72D1078AB46483E2DB7076E1DA`，8/8 Pass，c1 `19.687`/c2 `16.873`）。
唯一变量：把每核 `ceil(ntab/2)` 次 64 位标量 `SetValue` 换成 `CreateVecIndex` + int32 `Muls`（抄 `v326-vecgate` 的活代码形态），
槽位**不动**（仍 `oIXB`、仍 `NB` 项、仍 64 B 对齐）⇒ UB 布局与基线逐字节相同。
本包 kernel md5 `994F218D4E71AA18BDD9F49D7AEFB917`，142 480 B。详见 `ops/radius/v593-tabvec/NOTES.md`。

| 门 | 结果 |
|---|---|
| ① API 全部有出处（无自造类型/函数） | ✅ 全部逐字来自真机跑过的包；`DataCopyPad` 未动且本来就是 `DataCopyPadExtParams<T>` |
| ② `python -B build/_suite_vec.py v593-tabvec` | ✅ **29/29 PASS**；负控（步长改成 `DD*4+4`）⇒ **FAIL 20/29**，证明套件真的在测这段 |
| ③ 真机 `bisheng` 编译 + 装 | ✅ **`rc=0`，install `SUCCESS`**；内核 `.o` **363 576 B**（基线 362 808 B ⇒ **+768 B / +0.21%**）；staged 文件 md5 与包内一致（boot 逐文件 `ALL FILE md5 OK`） |
| ④ OUTBIN 逐字节 | ❌ **执行即 `rc=507035`**（§4） |
| ⑤ 同夹具两次一致 | 见 §4（基线两次 md5 同为 `a2752c099850a041e483b3f3b212df43`） |
| ⑥ `.o` 体积 | 363 576 B（**+768 B**） |
| ⑦ 真机计时 | 本包给不出（RE）；**用探针臂测到了造表本身的成本**（§5） |

---

## §4 真机判决：本包的机制在四个模板实例上全 RE

| 夹具 | 形状 | 实例 | 基线 `v574` | `v593` |
|---|---|---|---|---|
| F7 | `m75 K8 n1025 D3 fp32` | `<3,false>` | PASS `0/1200` | **RE 507035** |
| F1 | `m75 K8 n1024 D3 fp32` | `<3,false>` | PASS（另臂实测） | **RE** |
| G3 | `m75 K8 n1024 D2 fp32` | `<2,false>` | 未跑 | **RE** |
| F3 | `m20 K16 n256 D2 fp16` | `<2,true>` | 未跑 | **RE** |
| J8 | `m20 K8 n1025 D2 fp16` | `<2,true>` | 未跑 | **RE** |
| F4 | `m75 K32 n1024 D3 fp16` | `<3,true>` | 未跑 | **RE** |
| J3 | `m400 K64 n2049 D3 fp16` | `<3,true>` | 未跑 | **RE** |
| F6 | `m200 K64 n2048 D3 fp16` | `<3,true>` | PASS `0/25600` | **RE** |
| F8 | `m75 K8 n4097 D3 fp32` | `<3,false>` | 未跑 | **RE** |
| F5 | `m200 K64 n4096 D2 fp32` | **没进 `RadiusGridScan`** | PASS `0/25600` | PASS（**假绿**） |

`rc=507035` 原文：`EZ9999 ... the error is fftsplus aivector error, core id is 0 ... vec error info: 0x2000000c9`。

### 4.1 三条由此改写的旧结论

1. **「位置论」被否**：`TABLE_CLOSED.md` §2 把四次 RE 归因于「`oIX` 空槽有毒」。本包在 `oIXB`（正式槽）上同样 RE ⇒ 不是槽位问题。
2. **「`v326` 证明过这个原语」是错的引用**：`v326-vecgate` 的向量造表所在的臂 `RadiusVecGateScan` 在 8 个判题形状上**从未执行**
   （`build/tabhoist/FINDING.md` 插桩 `VGS/VGSH = 0`）⇒ 本仓**此前没有任何一张被真机执行验证过的向量造表**。本包是第一次真执行，崩。
   **纪律修订：抄一个 8/8 Pass 包的 API 只能保证名字/签名对，不能保证那段代码真能跑；必须看它有没有被插桩证明"真的执行了"。**
3. **`m=200 K=64 n≥4096` 这类夹具**在 fp32 上会被 L1903 的 `RadiusBucketScan` **短路**（`if (BucketScan(...)) return;`）⇒
   `RadiusGridScan` 整段不执行。**用它做 A/B，读到的恒等于 no-op。** 改 `GridScan` 的包必须用 `m=75 K=8` 这类形状做对照。

### 4.2 一个顺带发现的夹具缺陷（不是包的问题）

`F2`（`m20 K16 n1024 D2 bx=2 by=2 fp32`）在**基线 `v574` 上也是 `10/640` mismatch** ⇒ 是 `build/tabslim/mkfx.py` 生成的
`ref.bin` 在多批形状上与内核语义不符（判题 c2 是 Pass 的 ⇒ 错在夹具参考端）。**后续别拿 F2 做 OUTBIN 对照**，需要重生成。

---

## §5 这趟造表到底值几 µs（本仓第一次直接测到 `SetValue` 单价）

本包 RE 给不出时间，于是做**计时探针臂** `build/tabslim/pkg593d`：基线 `v574` 的造表**跑两遍**
（第一遍写错 1 位防编译器死存储消除，第二遍写对 ⇒ **OUTBIN 与基线逐字节相同**，F1/F7 均 `0/1200`）。
A = `v574`，B = `v574×2`。交替顺序、20 reps × 3 轮、取三轮里最好的 median：

| 夹具 | `ceil(ntab/2)` 次 64 位写 | A | B | **Δ = 一趟造表** | 单价 |
|---|---|---|---|---|---|
| F1 `n=1024` | 512 | 22.480 µs | 24.900 µs | **+2.42 µs** | 4.7 ns/写 |
| F7 `n=1025` | 513 | 22.160 µs | 24.880 µs | **+2.72 µs** | 5.3 ns/写 |

### 5.1 静态指令账（与上表互证）

| `n` | `ntab` | 每核 64 位 `SetValue` | 向量版 | 实测/外推 |
|---|---|---|---|---|
| 1024 | 1024 | **512** | `CreateVecIndex`+`Muls`+2 屏障 = 4 条 | +2.42 µs（**实测**） |
| 2048 | 2048 | **1024** | 4 条 | ≈5.0 µs（外推，未直测） |
| 4097 | 2048/块 | **1024 × 块数**（两块 ⇒ 2048） | 4 条/块 | ≈10 µs（外推，未直测） |

### 5.2 「`SetValue` 单条 cycle 有没有真机独立测过？」

**没有。** 本仓此前的 `4.9 ns/项` 是从 `build/devlab/notes/ENTRY_DECOMP.md` 里「造表后即 return」的差值
（`+2.1 / +10.1 / +10.3 / +16.7 / +19.1 µs` @ `n=320/900/1025/2048/4097`）反解出来的，一阶混杂了循环开销与两段代码的差异。
**上表是本仓第一次直接标定**，结论与之吻合（4.7~5.3 ns/次 64 位写）。

### 5.3 经济结论（决定"值不值得发炮"）

- 本血统已经被 `v427/v429` 优化过：「两个 32 位项打包进一次 64 位写」⇒ `n=1025` 只剩 513 次，**不是钱模型里的 `2×1025`**。
  所以「造表 5.6 µs / 占 c1 的 65%」**对 `v574` 血统要打对折**（≈2.5 µs / 约 13%）。
- **即使造表完全免费**：c1 `19.687 → 17.2` ⇒ +2.0 分 ⇒ **均分 +0.25**；c7/c8 同量级 ⇒ 合计 ≈ +0.5~0.6，而**均分判据是"只发预期 > +0.5"**，
  且 µs 级格的单发噪声 ±3 µs ⇒ 读数不可归因。
- ⇒ **不值得再投币**。真正的钱在启动/入口那 15 µs（`ENTRY_DECOMP`），不在造表。

---

## §6 建议（按价值排序）

1. **`v549-ubdeep` 不要发**：它与本包同机制、只是槽位从 `oIXB` 换成 `oIX`（更差）⇒ 已有真机 RE 证据，发它等于明知会负。
   「向量造表」整条线（含第三个槽位）**关闭**。
2. **把本文件 §4.1 第 3 条写进纪律**：改 `RadiusGridScan` 的包，A/B 必须用 `m=75 K=8` 形状；`m=200 K=64 n≥4096` 会短路。
3. **`F2` 夹具的 `ref.bin` 需重生成**（基线就 mismatch），否则任何人拿它做对照都会误判。
4. 若还要碰"造表"，唯一没试过的方向是**一次性**（每核只造一次，跨块复用）而不是"更便宜的造法" —— 但那只在 ms 级格上有份，收益 <0.05 均分。

## §7 复现入口

| 用途 | 命令 |
|---|---|
| 本机语义门 | `python -B build/_suite_vec.py v593-tabvec` |
| 真机两臂（基线 vs 候选） | `python -X utf8 -B build\tabslim\stage.py up/build/boot/pair/run/perf <arm>` |
| 探针臂（2× 造表、F2 关臂） | `python -X utf8 -B build\tabslim\stage3.py ... p593d`（`mk593d.py` 生成） |
| 夹具 | `build/tabslim/mkfx.py` + `build/tabslim/fx/F1..F10,G1..G5,J1,J3,J7,J8` |
| 逐夹具读数原始日志 | `build/tabslim/perf_593d.log` 等（本机 `build/tabslim/**`） |

> 状态：**本炮不上台**。`v593-tabvec` 留作证据；结论与 `ops/radius/v593-tabvec/NOTES.md` 一致。
