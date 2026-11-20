# v353-bigmk —— 第 152 炮（掩码落点 288 B → 1024 B）

## 1 为什么发这一发

第 151 炮 `v351-gm-inplace`（06:25:20；**包内不写别人的 sid**，见 AGENTS §4④）读数：
c1 `48.494 µs` Pass、c2 `17.780 µs` Pass、**c3 `Runtime Error`（仍 `507035`）**、c4–c8 `Skipped`。
⇒ `GatherMask` 的 `dst ≠ src0`（第 150 炮）与 **in-place**（第 151 炮，= v344 逐字原样、v344 真机 8/8）
   **两种形态都崩过** ⇒ **压实调用的形状无罪**，病灶不在"怎么写 GatherMask"。

逐项对账 `v351` 与 `v344`（本仓唯一真机 8/8 跑过同款压实的代码）后，剩下的**唯一量差**是掩码落点：

| 项 | v344（8/8） | v351 / v350（崩） |
|---|---|---|
| `CompareScalar` dst | `uint8` | `uint8` ✔同 |
| cmp 长度 | `al`（64 对齐） | `al`（64 对齐）✔同 |
| `GatherMask` 形态 | in-place | in-place（v351）✔同 |
| `GatherMask` count | 真实 `len` | 真实 `nvu` ✔同 |
| 掩码**落点大小** | **`VEC_SCH = 1024 B`** | **`LV_MK = 288 B`** ✗**唯一差** |

v344 自己在注释里写「1 bit/元素 ⇒ ≤128 B，**按 1024 B 留足**」—— 它的块只要 128 B 却留了 1024 B。
我方 2048 元素的块只要 256 B，只留 288 B（多 32 B）。

AGENTS §4.1 记着这条真机规则：**向量写按 32 B 落盘、不按 `calCount` 截断；不满足 ⇒ `ACL error 507035`（vector core exception）**。
掩码类写的取整粒度比 `count/8` 粗 —— 落点不足就是这一条。

## 2 唯一变量

`LV_MK`：`(((NB/8)+32)+31)/32*32 = 288` → **`1024u`**（与 v344 同值）。UB 峰值 +736 B，远低于 188 KB 闸门。

## 3 预期（三态）

1. **c3 `Pass`、c4–c6 出读数** ⇒ 定罪"掩码落点不足"，稠密扫跑通。按 `build/_expect_150.py` 的 k 表算档位，
   **逐格**报 µs 与 `t/tbest`（`build/_read_shot.py <sid>`）。
2. **c3 仍 `Runtime Error`** ⇒ 掩码落点无罪 ⇒ 剩下的嫌疑人只剩 `CompareScalar` 本身
   （`Adds/Mul/Add` 与 `Gather` 都在 v332 的 `RadiusVecGateScan` 里真机跑过）⇒ 第 153 炮 = **摘掉 `CompareScalar`**，
   `v352-maskword` 的思路不够（它也调 `CompareScalar`），要改成"不用掩码"的路径。
3. `c3 Wrong Answer` ⇒ 不崩了但语义错（槽号/自剔除/截断）⇒ 单变量修。

## 4 读法

1. 首看 c3 三态；不崩就**逐格**列 µs 与 `t/tbest`，与第 144 炮（2042.967 / 12646.850 / 10340.127 / 9675.800 µs）逐格比。
2. c1/c2 必须留在 45–50 / 13–20 µs（它们走另一条臂，本包不动）。
3. 报账不许只报均分：八格各自给 `t/tbest` 绝对变化。

## 5 与 `v351` 的逐字差异

- 仅 `LV_MK` 一行：`(((NB/8)+32)+31)/32*32` → `1024u`。
- 其余（`GatherMask` in-place、`CreateVecIndex` 每次重建、平面搬运、距离向量化、`RadiusPut`、空槽收尾）**逐字节未动**。
