# v640-tabvec —— 造表从「224 次标量写」换成「2 条向量指令」（唯一变量）

**血统**：`ops/radius/v639-duptail`（当前纪录，衍生均分 **31.47**，sid `6b03febb85ad43bbe038ce18`）
内核 md5 `148948B55F0B883E26BCDBD7E89A7F83` → 本包 `CFF0600C637B39D77F163A57F772337E`
**sid：见 §5（发货后回填）**

---

## 1. 唯一变量（文件 + 行）

`op_kernel/radius.cpp`，`RadiusGridScan` 的造表段（v639 的 L1119–1128）：

```c++
// 旧（v429 起，已 8/8 Pass 多次）：每核 ceil(ntab/2) 次 int64 标量写；ntab=447 时 224 次
for (; e + 1u < ntab; e += 2u) {
    const uint64_t lo = (uint64_t)(e * st);
    const uint64_t hi = (uint64_t)((e + 1u) * st);
    ix64.SetValue(e >> 1, (int64_t)((hi << 32) | lo));
}
if (e < ntab) { ix.SetValue(e, e * st); }
```

```c++
// 新：两条向量指令
const uint32_t na = (uint32_t)((ntab + 63u) & ~63u);              // 64 对齐，<= NB
LocalTensor<int32_t> tab(TPosition::VECCALC, oIXB, (uint32_t)NB);
CreateVecIndex(tab, (int32_t)0, (uint32_t)na);                    // tab[e] = e
Muls(tab, tab, (int32_t)st, (int32_t)na);                         // tab[e] = e*(DD*4) = 字节偏移
```

其余一字未动（表的内容逐项等价，见 §2 证明）。

## 2. 为什么等价（可证）

- 旧表项恒 `tab[e] = e*(DD*4)`，`e < ntab`；新表项对 `e < na` 恒 `e*(DD*4)`，`na >= ntab` ⇒ 覆盖旧表。
- `[ntab, na)` 这些多算出来的项**没有读者**：`ntab = min(n, NB)`，`valid = min(n-nbase, NB)`，`nvu = valid`
  ⇒ 两处读点 `Gather(...,nvu)`（拆平面）与 `GatherMask(...,nvu)`（命中压实）的下标恒 `< nvu <= ntab`。
- `na <= NB`：`ntab <= NB = 2048`，且 2048 是 64 的倍数 ⇒ 64 对齐上取不会溢出 `oIXB` 槽。
- `oIXB` 起点恒 64 元素（=256 B）对齐 ⇒ 满足向量原语的 32 B 对齐要求。

## 3. 为什么值得发（账）

c1 的四刀分解（全部判题机读数）：入口地板 **5.090**(`v623`) → prep **+1.597**(`v624`=6.687)
→ 算术链 **≈0**(`v637`=6.290) → `GatherMask`+取出+填充+落盘 **3.053**(`v626`=9.343)。
`prep` 的主项就是本包的造表：每核 224 次 `SetValue`，按 v624−v623 与 6~8 ns/次反推 ≈ **1.1 µs**。

**预期**：prep 1.597 → ~0.5 ⇒ 四个 µs 格（c1/c2/c7/c8 同一段每核固定活）各 **−1.0~1.1 µs**
⇒ 按逐格导数（c2 0.91、c8 0.72、c1 0.54、c7 0.49 分/µs）**均分 +2.5 ~ +2.9**，纪录 31.47 → **34.0~34.4**。

**预登记判据**：命中 = c1 ≤ 8.2 且 c2 ≤ 6.1（均分 ≥ 33.5，越过榜上第 5 名 33.51）；
落空 = c1/c2/c7/c8 变动都在 ±0.5 µs 噪声内（说明造表远低于 1.1 µs）。

## 4. 与三次历史 RE 的区别（不是重发）

v365（int32 `Muls`）/ v370（`ArithProgression<int32_t>`）/ v371（`int↔float Cast`）三次 Runtime Error
都落在 **`oIX`（UB 尾部预留槽）**、且写完之后没有 `PIPE_ALL`。本发：

1. 落在 **`oIXB`**（其后还有 `oRAW/oQY*/oQCT/oQFL`，不是尾部），
2. 写完立刻有 v639 L1130 的 `PipeBarrier<PIPE_ALL>()`，
3. 用 `CreateVecIndex` 出 ramp —— 该 API 已在官方同题 kernel 的**同一压实位置**、以及本仓 v326/v344 的真机形态里用过。

`docs/research/vector_api.md` L147/L157：A2 产品段 `Muls/Adds/Mins/Maxs/Add/Sub/Mul` 覆盖
**fp16/fp32/int16/int32** ⇒ int32 算术按文档是存在的，故推断历史三次是位置问题、不是算子类别问题。
**若本发仍首格 RE**，则「造表」整条线以第 4 个读数永久关闭，转去打 ms 格。

## 5. 判题读数（2026-11-23 17:09:10，sid `6b0402a285ad43bbe042a61e`）

**Runtime Error，首格即崩（c1 RE，c2–c8 Skipped），零读数。**

判决：**造表向量化这条线永久关闭（4/4 RE）**。四次都是「往 `RadiusGridScan` 的索引表写向量算术」：

| 炮 | 算子 | 落点 | 结果 |
|---|---|---|---|
| v365 | int32 `Muls` | `oIX`（UB 尾槽） | RE |
| v370 | `ArithProgression<int32_t>` | `oIX` | RE |
| v371 | `int↔float Cast` | `oIX` | RE |
| **v640** | **`CreateVecIndex` + int32 `Muls`** | **`oIXB`（非尾槽，后有 6 个槽）** | **RE** |

⇒ 换了缓冲位置仍然 RE ⇒ **不是 AGENTS 里「那个位置有毒」的结论，而是「这套工具链/平台上，在此内核里 int32 向量算术（及/或 CreateVecIndex）在真机上不可用」**。
`docs/research/vector_api.md` L157 说 A2 支持 int32，与实测不符 —— 该文档此行降级为 `[UNVERIFIED]`。
⇒ 224 次标量 `SetValue` 造表是**硬地板**，四个 µs 格的每核固定开销（≈1.1 µs）**不可再压**。
