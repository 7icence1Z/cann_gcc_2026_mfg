# v543-segvec —— seg 路（judge c2）的逐查询扫描向量化

## 0. 状态

**第 16 炮，未发**（本文件只写自己这一炮的 sid；发出去后由 lead 回填）。

## 1. 血统与唯一变量

| 项 | 值 |
|---|---|
| 血统包 | `ops/radius/v511-f2cast`（内核 md5 `6F3411CD4322865051C8058DFD018831`，HOST `95b4F570…` 未改） |
| 本包内核 md5 | **`CE081321D0CB6049930D6F5F68754308`** |
| 唯一变量 | `radius.cpp` 里 **`RadiusScanQuery` 的 fp32 窗口扫描** 由逐点标量改为向量（新增 `RadiusSegRange<DD>` L241-330，调用点 L351/358/364/368） |
| 不动 | `!seg` 全部路径、fp16 全部路径、写端 `RadiusPut`、空槽收尾、tiling、UB 其它偏移、`v313` 探针分支 |

`vecSeg` 默认 `true`；真机恒定义 `RADIUS_HAVE_VEC`，所以运行时行为**只**受本改动影响。

## 2. 为什么打这一格（已定量）

判题 c2 = 20.5 µs，`tbest` = 4.603。c2 是**唯一**还在走 `RadiusScanQuery` 的格子（v538 解的 `1+b+4c` 档位：c2/c8 = `(bx,by)=(2,2)`，c8 是 fp16 且 `bx==1` 走向量臂，c2 是 fp32 且 `bx==2` 只能走标量）。

三条真机读数证明**换读法无效**（fp32 seg 格 n=512）：4 路 GM 读 25.66 / 4 路 UB 读 24.08 / 8 路 GM 读 24.98 µs ⇒ 稳态 ~**24 ns/点 ≈ 46 cycle/点**，读的地址空间与飞行链数都动不了它。向量臂实测 roofline 是 0.156 cycle/元素（c3/c4/c5/c6 贴住）⇒ 理论上限 ~40×。

## 3. 前一版为什么在真机上判负（根因，必须记住）

v543 的第一版用 `DataCopyPad(blockCount=nvu, blockLen=4, dstStride=0)` 做"每点一块"的平面载入。**真机会把每个 4 B 块补齐成一个 32 B DataBlock** ⇒ 点 k 落在 UB 元素 `8k` 处，而比较长度 `al`、恒等下标表、三区逻辑全按"紧密排列"假设工作 ⇒ 只有 1/8 的点参与比较、命中下标 8 倍偏大、大多被区间过滤掉（`fills` 282→256、313→264），同时 1024 个微型块描述符带来 ~16 µs/查询固定开销 ⇒ 真机 **332.58 / 307.34 µs**（旧路 24.98 / 49.78）。

**本机 shim 的 `DataCopyPad` 把块按紧密排列拷贝**（`perBlock = blockLen/esize`），所以这个 bug 在本地从原理上**看不见** —— 这就是它能在 `_suite_vec` 全绿的情况下烧掉一次真机窗口的原因。

## 4. 本版形态（每一处都逐字照抄真机跑过的形态，没有自己发明）

1. **载入**：`blockCount=1, blockLen=valid*DD*4` 连续整块（= 官方同题 kernel 的 `copyParamsX{1, nb*4, 0, 0}`），`raw` 预留 **32 B 补位余量**（`valid=1023/DD=3` 时 `blockLen=12276` 不是 32 B 整数倍）。
2. **拆通道**：`Gather(c, raw, ix, 0/4/8, nvu)`，`ix[t] = t*DD*4`（字节域），与 v511 L1405-1412 的已验证搬运形态逐行一致（含 `Duplicate(…, SEGV_FAR)` 投毒）。
3. **压实**：`GatherMask(sl, ix.ReinterpretCast<int32_t>(), mk.ReinterpretCast<uint32_t>(), true, nvu, {1,1,0,0}, selv)` —— **一张表同时给 `Gather` 与 `GatherMask` 用**，与 v511 L1269 同形；取出后 `/ (DD*4)` 还原块内下标。
4. **表构造**：逐字抄 v511 L1119-1128（`LocalTensor<int64_t> vix64`，int64 视图两项一次写 ⇒ `ntab/2` 次 `SetValue`），一条查询建一次、四段共用。**没有用 `CreateVecIndex`**（表构造优化留到下一发，一次只动一件事）。

UB 布局对齐审计：`c0..tt` 0…20480、`sl` 24576（64 B 对齐）、`mk` 28672、`raw` 28928、**`ix` 41248（%32==0，`Gather`/`GatherMask` 的 pattern 必须 32 B 对齐）**，末尾 45 344 B（44.3 KB）。

## 5. 门禁（本机，全绿）

- `python -X utf8 -B build\_suite_vec.py v543-segvec` ⇒ **29/29 PASS**（`!seg` 路零漂移）。
- `python -X utf8 -B build\_suite_seg.py v543-segvec` ⇒ **PASS 8/8，0 不一致**；B 列 `gmsk = 44/45/94/41/(fp16 无)/40/43/2330`、`dc` 与之一致 ⇒ **向量分支确实执行了**（不是空跑）。
- **变异测试**（把下标还原的 `/ (DD*4)` 摘掉，复现真机"下标 8 倍偏大"）：`seg-n1024-d2-k16` 立刻红，`@row1 q=1 c=3 (slot=7): A=3 B=24`（3×8=24）⇒ **对拍台有检出能力**，不是自洽的假绿。
- 用例集：`n ∈ {512, 1024, 2500}`、`D=2/3`、`K=4/16`、稠密/`by=4`/`ign` 开；`half` 已调大到真的产生命中（`d3-k16` 原来 320 槽全空 ⇒ 写回路径根本没跑，已修）。

## 6. 预登记判据

- **赢**：c2 落到 **< 12 µs**（score_c2 由 21.4 → ≥ 33）⇒ 保留，并把表构造换成向量（下一发）。
- **平**：12~18 µs ⇒ 保留但不加码，先看均分。
- **负/错**：≥ 18 µs（≈ 旧路 20.5 没有净收益）或任何 WA/RE ⇒ **整包回退**，`seg` 路回到 v511 形态。
- 其它 7 格必须**逐格不动**（±3 µs 噪声内）；任何一格显著变化都说明改动漏到了 `!seg`/fp16 路。

## 7. 复现

```bash
python -X utf8 -B build\_mk_v543.py            # 若需重建（或以本包为准）
python -X utf8 -B build\_suite_vec.py v543-segvec
python -X utf8 -B build\_suite_seg.py v543-segvec
# 真机（窗口开着时）
python -X utf8 -B build\devlab\wr\wr511_mk.py build\devlab\wr\_pkg543 v543-segvec
$env:WR_PKG='_pkg543'; python -X utf8 -B build\devlab\wr\wr511_stage.py up
python -X utf8 -B build\devlab\wr\wr511_stage.py build
python -X utf8 -B build\devlab\wr\wr511_stage.py run 10 "0"
```

## 8. 已知剩余风险（按可疑度）

1. `GatherMaskParams{1,1,0,0}` 本地 shim **整段忽略**（连形参名都没有）⇒ 无法本地验证；已与 v511 同值，风险低。
2. `DataCopyPad` 尾部补位：已留 32 B 余量。
3. 造表 512 次/查询 ≈ 4 µs 会吃掉一部分收益 ⇒ 下一发单变量换成向量建表。
4. 若 `selv` 出参在真机上限幅异常，L327 有 `nh > SEGV_NB` 防御。

**c2 预期 `[UNVERIFIED]`**：6~10 µs 量级（推算，非读数）。
