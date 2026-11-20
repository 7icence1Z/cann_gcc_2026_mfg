# v351-gm-inplace —— 第 151 炮（`GatherMask` 改 in-place，与真机 8/8 的 v344 逐字同形）

## 1 为什么发这一发

只在**第 150 炮 `v350-noprobe1` 仍读 `ACL error 507035`** 时才发。
那样的话，`v350` 已经证明：探针 1、独立 `mk32` 句柄、"标量清掩码位"三者**都不是崩因**，
网格臂里与真机 8/8 形态不一致的地方就**只剩一处**：`GatherMask` 用了 `dst ≠ src0`。

`v344`（第 145 炮，真机 8/8）的形态是 **in-place**：
```
CreateVecIndex(ix, (int32_t)s, al);                                   // 紧邻重建
GatherMask(ix, ix, mk.ReinterpretCast<uint32_t>(), true, len, {1,1,0,0}, selv);
```
本包把 `v350` 改成同一形态（唯一变量）。

## 2 预期

- **c3 `Pass`** ⇒ **`GatherMask` 的 `dst ≠ src0` 被定罪**，稠密扫跑通，c4–c6 出读数（按 `build/_expect_150.py` 的 k 表算档位）。
- **c3 仍 `507035`** ⇒ 压实本身（`GatherMask` 任意形态）都不该出现在这条路上 ⇒ 下一步把压实换成
  **标量位扫描**（`mk8` 每 32 位一个 `GetValue`，纯标量、零向量 API，代价 ≈ +64 次标量读/查询），或者退回 `v332` 的标量选槽内层。
- `TLE` ⇒ 稠密扫跑通但太慢（每 (查询, 块) 多一次 `CreateVecIndex`）⇒ 先量化，再决定是否换标量位扫描。
- `c1/c2` 必须与第 144/148 炮同量级（46–50 / 13–20 µs）。

## 3 读法

1. 首看 c3 三态；只要不崩就**逐格给 µs 与 `t/tbest`**（用 `build/_read_shot.py <sid>` 的**实时** `best_time`），不许只报均分。
2. c4/c5/c6 与第 144 炮（12646.850 / 10340.127 / 9675.800 µs）**逐格**比。
3. 若 c3 读 `Wrong Answer`：说明不崩但语义有差 ⇒ 记 `precision`，先查 `RadiusPut` 槽号口径。

## 4 与 `v350` 的逐字差异（唯一变量 = `GatherMask` 落点）

- 插入 `CreateVecIndex(ixs, (int32_t)0, (int32_t)al);` + 两个 `PipeBarrier<PIPE_V>()`（in-place 覆盖后必须重建）。
- `GatherMask(sel, ixs, …)` ⇒ `GatherMask(ixs, ixs, …)`（dst == src0）。
- 取出循环 `sel.GetValue` ⇒ `ixs.GetValue`。
- 删除 `sel` 声明（原来只是 `oTT` 的别名 ⇒ **UB 与 v342/v350 逐位相同**，74176 / 92480 B）。

## 5 第 151 炮真机读数（sid `6aff775185ad43bbe049ca94`，2026-11-20 06:25:20）

| 用例 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|
| status | Pass | Pass | **Runtime Error** | Skipped | Skipped | Skipped | Skipped | Skipped |
| µs | 48.494 | 17.780 | — | — | — | — | — | — |
| precision | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |

**结论（一句话）：in-place 也没救 —— 而 in-place 恰是 v344 真机 8/8 的逐字原样
⇒ 压实调用的「形状」无罪；`v350`/`v351` 两次崩塌的共同分母在别处。**

- 已归零：`GatherMask` 的 `dst != src0`（第 150 炮）与 in-place（本炮）**都崩** ⇒ 不是「怎么写 GatherMask」。
- 已归零：`v350` 删掉的三处（探针 1 / 独立 `mk32` 句柄 / 标量清掩码位）—— 本炮里同样不存在，崩因不变 ⇒ 三者本就无罪。
- 与 v344 对账后剩下的**唯一量差 = 掩码落点大小**（v344 `VEC_SCH = 1024 B`；我方 `LV_MK = 288 B`）
  ⇒ 第 152 炮 `v353-bigmk`（唯一变量 = `LV_MK` 288 → 1024）06:56:00 武装。
- c1/c2 与第 144 炮同量级（46.247 / 17.203 ⇒ 48.494 / 17.780，+4.9% / +3.4%，在仪器噪声内）
  ⇒ 本包改动对未碰的格零影响，读数可信。
