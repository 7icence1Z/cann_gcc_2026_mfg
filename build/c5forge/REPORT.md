# c5forge 报告 —— c5 单格（`Radius` 04 点云计算）：**没有实打实的包**

日期 2026-12-05。执行者 = 单格攻击子代理 `c5forge`，目标格 = **c5**（fp16 / D=3 / K≥64 / 单批 / `n∈[57344,65536)`，实测 `n=61440`、`m≈1515`）。
产物位置：`build/c5forge/pkg/`（**不是** `ops/radius/` 下的变体包；见 §5，不许发）。

---

## 1. 结论（一句话）

**在现行本地门禁下，c5 这一格本轮交不出包。** 唯一够量级的机制（fp16 原生候选筛查）被**门禁的 shim 结构性封死**：
`half` 在本地桩里是位容器、**没有任何半精度算术**（§2 逐字），所以任何"半精度张量算术"的包**都不可能在本地编译通过**，
而"两门全绿"是发炮的前置条件。⇒ 这不是"没人想到"，而是**"没有任何本地门禁能编译/校验它"**。

---

## 2. 封死点（可复核，全部是本次实测）

本地 TU = `build/research/2dtile/shim2dt.h`（基座）+ `build/v2202_suite/shim_sort.h`（排序族）：

1. `struct half { uint16_t bits; };` —— 桩自己的注释：
   > `[fp16gate] half = 2 字节 POD。真机是 __fp16/float16 标量类型；本包里 half 只做**搬运与译码的载体**（不做任何 half 算术）⇒ 用位容器代替即可。`
   全文件对 `half` **零 operator**（`re.finditer(r'operator\s*[<>=+*/-]+')` 命中数 = 0）。
2. 逐元素算术是**泛型朴素实现**：`template<typename T> void Maxs(LocalTensor<T> dst, const LocalTensor<T>&src, T s, uint32_t count) { … dst.p[i] = src.p[i] > s ? …}`。
   对 `T = half` 直接 `>`/`+` ⇒ **编译错误**。`Sub/Mul/Add/Adds/Muls/Duplicate` 同形。
3. `(half)float` 也编不过：`half` 只有 默认/拷贝/移动 三个构造函数（g++ 报 `no matching function for call to 'AscendC::half::half(float&)'`）。
4. **能用的**：`Cast(LocalTensor<float>, const LocalTensor<half>&, …)` 与**反方向** `Cast(LocalTensor<half>, const LocalTensor<float>&, …)` 都有；
   `GatherMask` 是 `template<typename T>`（纯元素搬运 ⇒ 对 `half` 可编）。
   ⇒ 只有"装载/搬运/译码"类能过闸，**一切 half 算术不能**。

**因此**：`FACTS.md`（L8648–8709）记的那条"全榜没人吃过 fp16 的 lane 红利"，
不是"没人试过"，而是**试了也过不了闸**——这一族在当前门禁形态下对所有 agent 关闭。

---

## 3. 已完成的机制设计（存档，门禁一旦放开即可复活）

唯一变量：`RadiusCellGroup` 的候选筛查（点到盒距离 + 阈值比较 + 掩码压实）**全程改跑原生 fp16**，
精确复核 `RadiusCellExact/ExactFast`、池子格式（fp32 SoA）、first-K 扫描序、写回**全不动**。
分发条件：`if constexpr (FP16 && DD == 3) { if (a.r2 < 6.0e4f) { RadiusCellGroupHalf(...); return; } }`
⇒ DD==2 / FP32 / 其它 `r2` 的模板实例**逐字节不变**（`if constexpr` 丢弃分支不实例化）。

- **UB 零增长**（c5 的 UB 是 100% 占满、一个字节都没有）：6 张 2048 半元面 = 8 KB，全部落在"每 slab 短命"的既有区域——
  `hp(0..2)` 复用 `plane(0..2)` 的前 4 KB（半精度路径不再调用 fp32 的 `RadiusCellLoad`），`hw/hd/ht` 复用 `dist` 的后 12 KB
  （`dist` 只在 flush 的精确复核里当累加器；flush 后的重新装载会把它们整块重写）。fp32 的 `Cast` 落点用 `u.term`（装箱期死）。
  三个 `static_assert` 已写进源码。
- **算子账**（每 2048 点半元面，基准 67 584 lane 单位）：去交错 `Cast` 6144 → **0**；3×`GatherMask` 18 432 → **9 216**（128 half lane/拍）；
  盒内 15 op 30 720 → **15 360**；索引 `Adds` 2 048（不变）；`CompareScalar` 2 048 → 在 fp32 上 2 048（不变，阈值用 `term`）；
  4×`GatherMask` 压实 8 192 → **4 096**；另加半→fp32 `Cast` 2 048（单次）。
  ⇒ **45 056 / 67 584 = −33 %**（`GatherMask` 直接吐 half），`packed(d)` 前再加一次 `Cast` 仍只剩 −33 %；
  若 `GatherMask` 需 uint16 重解释则 **−33 %**，最坏（压实退回 fp32 对拍）**−19.5 %**。
  折算全身：`196.578 µs` → **141~158 µs**；`r=2.58 ⇒ 单格 29.97（+5.2）⇒ 均分 +0.65`；`−33 % ⇒ +0.83`。
- **保守性证明**（候选集只增不减，可写进 NOTES）：输入本身是 fp16 ⇒ 解码精确；fp16 每级舍入相对误差 ≤ 2^-11，
  D=3 至多 5 级 ⇒ ≤2.5e-3，阈值放大 `r2*1.02+2e-2` 后留余量；平方上溢到 +inf ⇒ 比较必假，而 `r2 < 6e4` 时溢出点必在半径外；
  盒边界 `lo/hi` 转 half 的舍入方向不敏感（只会把盒收错方向变成"距离偏大"⇒ 多收）；次正规下溢只让距离偏小 ⇒ 多收。
  全为正项平方 ⇒ 无抵消。
- **反证条件（预登记）**：任一格 WA/RE；或 c5 实测 `> 180 µs`（说明没兑现）；或 `bn=40` 下有核 `ok=0`。

**代价**：`RadiusCellGroupHalf` 需要 `Maxs/Mins/Sub/Mul/Add` 的 half 版 + 一次 `Cast(half→float)` + `GatherMask(half)`。
前一半正是 shim 缺的那块（§2）。

## 4. 复活的唯一路径

需要**用户下令**扩本地门禁（`build/research/2dtile/shim2dt.h` 在冻结区）：
给 `half` 加 `operator float`/算术（按 IEEE 往返舍入实现）并补 `Cast(half↔float)` 语义；
再补 3 条用例：`fp16 ∧ D=3` 的稠密 / 稀疏（命中率 10~20 %）/ `r=0`。
工作量约半天（shim 是 20 KB 的朴素 C++）。**不扩 shim ⇒ 这一族对所有人关闭，别再派人。**

## 5. 残余（都够不着 +0.5，不建议发）

1. **只把去交错改半精度**（`GatherMask(half)` + 三次 `Cast(plane←half)`）：只用 shim 已有的 API，**能过闸**，
   但只去掉 9 216/67 584 = **−13.6 %** 的盒内算子 ⇒ 全身约 −9 % ⇒ 均分 **+0.19**。低于发炮判据。
2. `RadiusCellExactFast` 在 c5 上**从不执行**（`cleanSinglePass=false`：池子 4 096 太小、每组要中途 flush 十几次 ⇒
   永远走慢的 `RadiusCellExact`）。这是**结构性损失**但它和 `v1942` 的快路契约绑在一起，单改风险高，本轮未动。

## 6. 边界自检

- `ops/radius/` 下**没有**新包（WIP 已移出，`ops/radius/v2545-c5forge` 不存在）；既有包/`data/`/`tools/`/`docs/`/`refs/` 一字未改。
- WIP 源码 `build/c5forge/pkg/op_kernel/radius.cpp`：**358 888 B**、LF 干净（`\r\n = 0`、裸 `\r = 0`、控制字符 0、`U+FFFD` 0）。
- `pkg/NOTES.md` 是**从 `v2523-c4dbl` 整目录复制来的血统注释**，不是本包的 NOTES；本包未成包，勿当交付物。
- 未发炮（`fire_pkg.py` / `cannjudge.py submit` 一次没跑），无 git 变更。

---

## 7. 追加（12:5x，lead 授权自建门禁后）：**这一族不是被门禁挡住的，是被 `GatherMask` 的 dtype 挡死的**

拿到授权后我建了 `build/halfgate/`（`shim_half.h` = 手写 RNE 的 binary16 `+ - * > < ==`，`run_suite_half.py` = 复制 runner 并追加该扩展段，
`HALFGATE_SPLICED` 防止二次 include，输出天然落在 `build/halfgate/_out/` 不与 7 个并行 agent 抢目录）。
扩展本身**成功**（半精度算术现在能编译、能跑），但随即撞到第二条、也是决定性的一条：

**`build/research/2dtile/shim2dt.h` L442–455（本项目从第 146 炮起就有的真机纪律，不是门禁的懒惰）：**
> `ShimIdxTensorOk<T>::value` = `T == int32_t`；`static_assert(..., "[146] GatherMask 的落点/索引张量必须是 int32_t（真机形态 v344:1373）")`

⇒ **`GatherMask` 在两个方向上都只能收 `int32_t` 张量**。c5 的盒内算子账里，两张 `GatherMask`（去交错 18 432 + 压实 8 192 = **39 %**）
是**字节搬运**、锁死在 4 字节元素上 ⇒ fp16 的 2× lane 只可能落在算术那 30 720 单位上（最多 −15 360），
而为了让压实仍走 4 字节，坐标必须先从 half 转回 fp32（3×2 048 = **6 144**）把这笔收益吃掉 40 %：
净 **−9 216 / 67 584 ≈ −13.6 % 的盒内算子 ≈ 全身 −9 % ⇒ 均分 +0.19**。**够不着 +0.5 判据。**
（这与 §3 里 −33 % 的乐观账**不矛盾**：那笔账的前提正是"`GatherMask` 直接吐 half"，而这个前提与第 146 炮纪律冲突，已作废。）

**结论升级**：c5 的 fp16 lane 红利**不是"没人试过"、也不是"门禁不给"，而是"搬运占 39 %、且搬运不吃 lane 宽度"** ⇒
按现有算子结构，这一族的天花板是 +0.19 均分。**建议按"已闭"处理，别再派人。**
`build/halfgate/` 是本次留下的**可复用资产**：任何未来要做半精度算术的门禁，直接 `run_suite_half.py` 即可（它只补算术，不补 dtype 放宽，
这一点必须保留——放宽 `ShimIdxTensorOk` 就等于复现第 146 炮）。
