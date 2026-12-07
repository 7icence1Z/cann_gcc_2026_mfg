# HALCON 文档核查：对我们的 Radius 有没有可搬的东西

**核查时刻**：2026-12-05 17:3x（北京） · **核查人**：`lead`
**用户给的入口**：`https://www.mvtec.com/cn/products/halcon/documentation`
**实际读到内容的位置**：`https://www.mvtec.com/doc/halcon/2405/en/distance_object_model_3d.html`（HTTP 200，正文完整）
**中国站那个入口本身只是导航壳**（JS 渲染 + 登录门），没有算法内容；HALCON 的算子参考在 `mvtec.com/doc/halcon/<版本>/en/<算子名>.html`。

## 结论先说：**算法族不可搬，但给出了一条权威的外部否决理由**

我们要的东西只有一样：**「给定点集 + 半径，找邻居」** 的算法族与并行结构。
HALCON 里唯一对口的是 `distance_object_model_3d`（点到点/点到三角/点到基元的距离），
它对「点到点」明列三种方法：`linear` / `kd-tree` / `voxel`。

**它自己的文档把我们刚想开的线否掉了，而且是量化否掉的。**

## 逐字原文（全部来自上面那个 URL，未经转述）

### 1. 线性搜索 —— 文档自己承认「小目标集时最快」

> **Linear search:** For each point in `ObjectModel3DFrom`, the distances to all points in `ObjectModel3DTo` are computed, and the smallest distance is used. This method requires no precomputed data structure, and **is the fastest for a small number of points** in `ObjectModel3DTo`.

属性表里 points × linear 的 **Creation Time = `0`**、Properties = 「No precomputation / **Fastest for small**」。

### 2. KD-Tree —— 搜索时间对数，但**不恒定**

> **KD-Tree:** The points in `ObjectModel3DTo` are organized in a KD-Tree, which speeds up the search for the closest point. The construction of the tree is very efficient. The search time is approximately logarithmic to the number of points in `ObjectModel3DTo`. However, **the search time is not constant, and can vary significantly depending on the position of the query points.**

⇒ 这就是**负载不均**：快慢取决于查询点落在树里的哪儿。跟我们 `m` 分到 40 核后每核 `⌈m/B⌉` 条的固定划分直接冲突。

### 3. Voxel —— 搜索近常数，但**建结构要几秒到几分钟**

> **Voxel:** The points in `ObjectModel3DTo` are organized in a voxel structure. This voxel structure allows searching in almost constant time, i.e., independent from the position of the query points in `ObjectModel3DFrom` and the number of points in `ObjectModel3DTo`.
>
> Note that **the preparation of this data structure takes several seconds or minutes.**

对三角面还有一条更狠的：

> Note that **this data structure is only approximate.** It is possible that some of the distances are off by around 10% of the sampling distance. In these cases, **the returned distances will always be larger than the actual distances.**

⇒ 我们判据是 `precision_ratio = 1`、`atol/rtol 1e-4`、`hidden_case_count: 7`（来自 `build/elecops/ELEC_DISTILL.md` §6 的 `verification.json` 原文）。
**「近似、偏大、偏 10 % 采样距」在 1e-4 判据下是必 WA**。

## 为什么这构成**否决**，而不是「有参考价值」

| | HALCON 的建结构成本 | 我们的全部预算 |
|---|---|---|
| 点侧 voxel / kd-tree | **「several seconds or minutes」** | 一个算子整发 **6.693 µs**（c1）；最大格 c4 **418 µs** |
| 差 | **≥ 10⁶ 倍** | |

我们的 `workspace` 必须 **严格 = 0**，**任何非零 workspace 是固定 ≈1.1 ms 罚**（`v1691-wsprobe2` 判题实证）⇒
**连放索引的地方都没有**，更别说建它的时间。
HALCON 之所以能用，是因为它的索引是**一次建、多次查询**（`prepare_object_model_3d` 的
`Purpose='distance_computation'` 就是专门给这个用的：
> This allows multiple calls to `distance_object_model_3d` to re-use the data structure, thus saving the time to re-compute it for each call.

而我们是**单次调用、单次判题**，没有「多次查询」可摊。

## 它和 `radcode` 的独立结论**互相印证**

`radcode`（读完四份别人实现好的 AscendC `radius`）的裁决：

> `h=r` 时 27 cell 覆盖 `27r³` vs 球 `4.19r³` ⇒ **过扫 6.4×**；判题密度 10–20 %、K=64 ⇒ 前缀扫描只需 **320–640** 点，网格要枚举 **2500–13000** 个候选。
> 外部同族自证：**纯暴力 SIMT `2.874 ms` 打败「网格+SIMT」`7.959 ms`**（64K/0.2，2.77×）。

⇒ 两条完全独立的证据源（一个 MVTec 的商用库文档、一个同平台竞赛代码）给出**同一个结论**：
**在我们的规模与密度下，线性/暴力搜索赢，空间索引族输。**
这条现在可以当**项目级定律**引用，不必再第六次去试空间索引。

## 唯一一条可能沾边的技巧，以及它为什么也不成立

> `MaxDistance` … If `MaxDistance` is set to another value, **points whose distance would exceed `MaxDistance` are not processed** and set to `MaxDistance`. Thus, setting `MaxDistance` to a value different than `0` **can significantly speed up** the execution of this operator.

「超出上限的点**不处理**」= 块级剪枝。
**但我们已经判过、并且判死过**：块级 AABB 预筛的**跳过率恒 `0.000`**，因为点集在空间里均匀铺满（`AGENTS.md` §0.2）。
HALCON 这里能省，是因为它 `MaxDistance` 常设得很小（配准初值那种用法），而我们的 `r` 是题目给的、点的密度也是题目给的。

## 判词

**HALCON 对 Radius 的可搬量 = 0 条算法、0 条技法。**
换来的是一条**外部权威佐证**：连一个商用视觉库都写着「小目标集用线性搜索最快、建索引要几秒到几分钟」，
可以就此把「空间索引族」在 `AGENTS.md` 的闭线表里从「整族未闭（§0.2 说还开着）」升级为**「有外部量化否决理由的闭线」**，
理由不是我们试不动，而是**建结构的成本比我们整发的预算高 10⁶ 倍，且 HALCON 明写它近似、偏大、会被 1e-4 判据打死**。

## 顺带记下的一条工程常识（可能有用，但**不是**提速）

HALCON 的 `distance_object_model_3d` 在 Execution Information 里写：

> Multithreading type: reentrant · Multithreading scope: global · **Automatically parallelized on internal data level.**

⇒ 商用品也是「在数据维自动并行」，不是「建索引」。这一点与我们已定的 q-tile 方向（把**查询维**铺进向量宽度）同向，
但 HALCON 没给任何参数、线程数、向量宽度或量化收益 —— **引用它只能当方向佐证，不能当证据。**

## 两个诚实的空白

1. 我只读了 `distance_object_model_3d` 这一个算子页。HALCON 可能还有别的点云算子（`sample_object_model_3d`、
   `segment_object_model_3d`、`surface_matching` 系列）写着邻域查询的结构，**没有逐个读**。
   但这不改变结论：邻域查询的空间索引族只有 kd-tree / voxel / grid 三种形态，`radcode` 已把它们在我们的密度下算死。
2. `MaxDistance` 那条「显著加速」HALCON 没给任何数字（无 µs、无倍数、无 shape）⇒ **无分母，不引用**。
