# BARRIER_PATCH —— `v439-tightscan` 同步点补丁草案

> **基线（逐字节锚点）**：`ops/radius/v439-tightscan/op_kernel/radius.cpp`
> md5 **`8A666E12A018C94AF7FB0790CA85CE96`**，`104006 B`，`1647` 行。
> **本文件是草案，内核文件一个字节都没改**（题目要求：不许动内核）。落地由 `tightloop`（v440 正在同一文件上）或下一发的人决定。
> 判据与理由见 [`BARRIER_INVENTORY.md`](BARRIER_INVENTORY.md) 的对应行号；本文件只给"怎么改"。
> **收益一律 `[UNVERIFIED]`**：本会话没有 NPU、没有判题额度，一个数都没量过。

---

## 0. 先看结论：这份草案只有 3 个 hunk，2 个不值一发

| hunk | 位置 | 动作 | 语义风险 | 预期收益（c4） | 值不值得单独发 |
|---|---|---|---|---|---|
| **P1** | L1121 | 删 1 行 `PipeBarrier<PIPE_ALL>()` | 低（三条论证，见清单 §2-A2） | **0.01 cyc/对 ⇒ ±0 µs** | **不值**，搭车 |
| **P2** | L1087 | `PIPE_ALL` → `S_V(3)` 定向事件 | 低（本函数 L1186 已在用同方向） | 35 cyc/**核** ⇒ **±0 µs** | **不值**，搭车 |
| **P3** | L982 / L996 / L1186 / L1228 / L1238 | `sel` 双缓冲（`oIX` 空槽 + 末尾追加 8 KB），`S_V` 降到每 2 条查询一对 | **中**（WAR 跨度从 1 次迭代变 2 次，靠"标量按序退休"这一条 ISA 论证） | **−6 ~ −42 µs（−0.4% ~ −2.7%）** | 只搭车 + 必须真机 OUTBIN |

**三条都不该单独占一发炮**（现行发炮门：预期均分增益 > +0.5；c4 −2.7% 只值 ~+0.03）。
**P1+P2+P3 打包搭在最近一次"反正要发"的语义包上**是唯一合理用法。

---

## 1. P1 —— 删 L1121 的整管排空

**位置**：`RadiusGridScan` 的 `qbase` 轮循环内，紧跟在"每查询 `qy*`/`qct` 初始化"之后、块循环之前。
**执行频率**：每轮（每 512 条查询）**1 次**。

### 粘贴前（L1119-1123，原文逐字）

```cpp
            if (canScan) { ++remain; }
        }
        PipeBarrier<PIPE_ALL>();

        for (int64_t nbase = 0; nbase < n && remain > 0; nbase += NB) {
```

### 粘贴后

```cpp
            if (canScan) { ++remain; }
        }
        // [P1] 删掉上一版这里的 `PipeBarrier<PIPE_ALL>()`：上游只写了 `qy0/qy1/qy2/qct`（标量），
        //   它们的三个读者（L1184 / L1188-1190 / L1257）**也全在标量流水**，`SetValue -> GetValue`
        //   同流水天然保序；布局表（L978-982 的 oQY0..oQFL）与 raw/c*/d2/tt/sel/ix/mk8 **零重叠**
        //   ⇒ 没有任何 MTE2/V 指令会写它们。唯一的跨流水 RAW（标量写 ix -> Gather/GatherMask 读）
        //   由 L1087 那道负责，且在本行之前。

        for (int64_t nbase = 0; nbase < n && remain > 0; nbase += NB) {
```

### 反证条件

删完如果 c1/c7（小 `m`、轮数多）反而慢 > 2 µs ⇒ 说明 `PIPE_ALL` 在这条路径上承担了某个我没看见的序（最可能是编译期把它和 `nq` 的循环展开配对）；此时只回滚 P1，保留 P2/P3——**三处互不依赖，可单独回滚**。

---

## 2. P2 —— L1087 降成定向 `S_V` 事件

**位置**：`RadiusGridScan` 入口，标量建 `ix64`/`ix` 字节偏移表之后。
**执行频率**：每核每次调用 **1 次**（`c3`–`c6` 每核 1 次）。

### 粘贴前（L1084-1088，原文逐字）

```cpp
        if (e < ntab) { ix.SetValue(e, e * st); }
    }
#endif
    PipeBarrier<PIPE_ALL>();
    // ===== [v427 · 第 177 炮] **一张表顶两张**（本炮唯一变量）=====
```

### 粘贴后

```cpp
        if (e < ntab) { ix.SetValue(e, e * st); }
    }
#endif
    // [P2] 只要 S(标量写 ix) -> V(Gather/GatherMask 读 ix) 这一条事件，不需要三条流水互等。
    //   本函数 L1186-1187 已经在用同方向、同形态的 `S_V`；反向（V->S）的替换由第 127 炮
    //   `v417-vsflag` 在真机上证过（PIPE_ALL -> SetFlag/WaitFlag<V_S>）。
    SetFlag<HardEvent::S_V>(3);    // 事件号 3：本函数已用 0(S_V)/1(V_MTE2)/2(V_S)，避开
    WaitFlag<HardEvent::S_V>(3);
    // ===== [v427 · 第 177 炮] **一张表顶两张**（本炮唯一变量）=====
```

### 注意事项（这条是硬要求，不是建议）

`HardEvent::S_V` 的 `TEventID` 是 4 槽（0-3）。本函数现状：`0` 被 L1186/1187 反复占用、`1` 归 `V_MTE2`、`2` 归 `V_S`。**必须用 3**；若有人先用了 3，会与 L1186 的每查询握手互相吞掉对方的 flag ⇒ 静默错序。

---

## 3. P3 —— `sel` 双缓冲，把每对一次 `S_V` 降到每 2 条查询一次

**为什么这是"缩频"而不是"删"**：`S_V`(L1186) 保的是 WAR——上一迭代标量读 `sel`(L1238) 必须先退休，本迭代 V 才可写 `sel`(L1228) 与 `tt`(L1196)。`sel` 现在建在 `oTT` 上（L996），与 `tt` **同址**，所以这一对同时保两条 WAR。**方向是 S→V，`V_S`(L1232) 反方向，替代不了。** 删掉 = 静默 WA（`_suite_vec` 的桩把 flag 实现成空语句，抓不到）。
**缩频的前提**：`sel` 有自己的双缓冲 ⇒ 第 q 条查询的标量读与第 q+2 条查询的向量写不再同址 ⇒ 每 2 条查询一对 `S_V` 即可覆盖。

### 3.1 追加 UB 槽（L982 与 L983 之间）

#### 粘贴前（L977-984，原文逐字）

```cpp
    const uint32_t oRAWH = cur; cur = ((cur + (uint32_t)((FP16 && !NRC_GM_PLANE) ? (NB * DD * 2) : 0) + 63u) & ~63u);
    const uint32_t oQY0 = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);
    const uint32_t oQY1 = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);
    const uint32_t oQY2 = cur; cur = ((cur + (uint32_t)((DD == 3 ? QM : 1) * 4) + 63u) & ~63u);
    const uint32_t oQCT = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);
    const uint32_t oQFL = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);
    const uint32_t ubEnd = cur;
```

#### 粘贴后

```cpp
    const uint32_t oRAWH = cur; cur = ((cur + (uint32_t)((FP16 && !NRC_GM_PLANE) ? (NB * DD * 2) : 0) + 63u) & ~63u);
    const uint32_t oQY0 = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);
    const uint32_t oQY1 = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);
    const uint32_t oQY2 = cur; cur = ((cur + (uint32_t)((DD == 3 ? QM : 1) * 4) + 63u) & ~63u);
    const uint32_t oQCT = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);
    const uint32_t oQFL = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);
    // [P3] `sel` 双缓冲：两段 NB*4 B，在第一段（= 空槽 oIX）之外再追加一段。
    //   ① `oIX`（L971）本来就是"保留的空槽、已无消费者"（L972 有显式 (void)oIX），尺寸恰好 NB*4 B；
    //   ② 第二段**追加在 ubEnd 末尾**（不是插在中间）⇒ oMK..oQFL 的地址**一个都不动**
    //      （第 164 炮 v378 的教训是"末尾追加不动布局"，那发的 +8 µs 来自它自己的标量循环，
    //        不是布局移位；本 hunk 不新增任何每核无条件循环）；
    //   ③ 预算：DD=3/NB=2048 现状 ubEnd ≈ 90.3 KB，本 hunk 后 ≈ 98.3 KB；fp16 再 +12 KB ≈ 110.3 KB；
    //      **远低于 L988 的 188 KB 静态闸** ⇒ 不会把任何形状推进"交回门控臂"的回退支。
    const uint32_t oSEL2 = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    const uint32_t ubEnd = cur;
```

### 3.2 把 `sel` 从 `oTT` 搬走（L996）

#### 粘贴前

```cpp
    LocalTensor<int32_t>  sel (TPosition::VECCALC, oTT,  (uint32_t)NB);   // GatherMask 落点（int32；复用 tt：不交叠 src）
```

#### 粘贴后

```cpp
    // [P3] `sel` 不再复用 `oTT`（原写法让 S_V 同时保 "sel 的 WAR" 与 "tt 的 WAR" 两条，不能缩频）。
    //   双缓冲：q 偶 -> sel2[0..NB)，q 奇 -> sel2[NB..2NB)。第一段落在空槽 oIX 上，第二段在 oSEL2。
    //   `NB*4` 是 256 B 的整数倍 ⇒ 两段都保持 64 元素（256 B）对齐。
    LocalTensor<int32_t>  sel2(TPosition::VECCALC, oIX,  (uint32_t)(NB * 2));
```

### 3.3 `S_V` 改成每 2 条查询一对（L1186-1187）

#### 粘贴前

```cpp
                int64_t cntq = (int64_t)qct.GetValue((uint32_t)q);
                if (cntq >= kk) { continue; }
                SetFlag<HardEvent::S_V>(0);
                WaitFlag<HardEvent::S_V>(0);
                const float yy0 = qy0.GetValue((uint32_t)q);
```

#### 粘贴后

```cpp
                int64_t cntq = (int64_t)qct.GetValue((uint32_t)q);
                if (cntq >= kk) { continue; }
                // [P3] 每 2 条查询一对：sel 双缓冲后，第 q 条的标量读与第 q+2 条的向量写不同址，
                //   跨度内还夹着第 q+1 条的一次 V_S 全排水（L1232，标量在此阻塞到 V 完成）
                //   ⇒ 这一对只需每隔一条给一次。
                if ((q & 1) == 0) {
                    SetFlag<HardEvent::S_V>(0);
                    WaitFlag<HardEvent::S_V>(0);
                }
                const float yy0 = qy0.GetValue((uint32_t)q);
```

### 3.4 `GatherMask` 的落点与取出（L1228 / L1238）

#### 粘贴前

```cpp
                uint64_t selv = 0;
                GatherMask(sel, ix.ReinterpretCast<int32_t>(), mk8.ReinterpretCast<uint32_t>(), true, nvu,
                           {1, 1, 0, 0}, selv);
```

#### 粘贴后

```cpp
                uint64_t selv = 0;
                const uint32_t so = (uint32_t)((q & 1) * NB);       // [P3] 本条的 sel 段起点（元素号）
                GatherMask(sel2[so], ix.ReinterpretCast<int32_t>(), mk8.ReinterpretCast<uint32_t>(), true, nvu,
                           {1, 1, 0, 0}, selv);
```

#### 粘贴前（L1236-1238）

```cpp
                for (int64_t r = 0; r < nh && cntq < kk; ++r) {
                    // [v427] sel 的语义从「块内下标」变成「块内字节偏移」⇒ 除以 `DD*4`（模板常量）
                    const int64_t g = nbase + (int64_t)(sel.GetValue((uint32_t)r) / (int32_t)(DD * 4));
```

#### 粘贴后

```cpp
                for (int64_t r = 0; r < nh && cntq < kk; ++r) {
                    // [v427] sel 的语义从「块内下标」变成「块内字节偏移」⇒ 除以 `DD*4`（模板常量）
                    // [P3] 双缓冲：读本条的 so 段
                    const int64_t g = nbase + (int64_t)(sel2.GetValue(so + (uint32_t)r) / (int32_t)(DD * 4));
```

### 3.5 落地前必须先编过的一件事

`sel2[so]` 用的是 `LocalTensor::operator[]` 取子视图。**本文件已有同形先例**（L642 `WholeReduceMax(gg[gb], …)`、L645 `gg[gb + 128]`），所以形态本身不是新的；但 `GatherMask` 的 `dstLocal` 参数要的是**可写的** `LocalTensor`，子视图是否被它接受**只在真机/工具链上能确认**。
⇒ **落地顺序**：改完先 `python -X utf8 -B build\_suite_vec.py v44x-<名>`（编译 + 29/29 逐字节），编不过就退化成"Hunk 3.1+3.2 只搬 `sel` 到 `oIX` 不做双缓冲，`S_V` 保持每查询一对"——那一版是**纯布局搬家、零同步变更**，收益 0，但可以作为 v440 的前置清理。

### 3.6 P3 的反证条件（写下来，发完对）

| 观测 | 结论 |
|---|---|
| c4 降 ≥ 10 µs（≥0.7%） | 缩频有效，`b` 按 10–40 cyc 记；把同一手法用到 L1232（需先摘掉 `selv` 计数，见清单 §4-①） |
| c4 变化在 ±5 µs | 与"`b ≤ 10 cyc`"的既有读数一致 ⇒ **同步线正式关闭，别再回头**（清单 §5.1） |
| c4 变慢或出现逐槽差异 | 双缓冲的跨度不够（WAR 并未真的被 2 次迭代隔开）⇒ 回滚 P3，只留 P1/P2 |

---

## 4. 明确**不**做（这几条一定会有人想改，先把否证写在这里）

| 不做的改动 | 为什么不做（一句话） |
|---|---|
| 删 L1186-1187 的 `S_V` | 它是 `sel`/`tt` 的 S→V WAR 唯一守卫；删了不会崩，只会静默错几个邻居槽（`_suite_vec` 抓不到，桩里 flag 是空语句） |
| 删/改 L1232-1233 的 `V_S(2)` | 硬约束；且 `selv` 计数走标量状态路径，本仓旧口径（`FIXED_COST_MINING.md` §4-⑤）要求这半边用 `PIPE_ALL` —— 这一处**不是优化对象，是待复核的风险点**（清单 §6-①） |
| 把 L1250 的 `V_MTE2` 提到 `Gather` 之后 | 不省时间：flag 只负责"不许越界"，不负责"把下一块 DMA 发出去"；下一块 `DataCopy` 仍在标量尾段之后 ⇒ 净 0 |
| 给 `raw` 加双缓冲预取 | ≤1%（c3 的 devlab 分解：每块固定件 1613 cyc 里 3×`Gather` 占 ~1230，DMA 只剩 ~380）⇒ 不值一个新变数 |
| 冷路径 L610/614/633/639（及 fp16 孪生 L790/795/821/827）四删 | 判题 8 格全部 `n≥1024` ⇒ 那条臂（`n<256`）零收益；改了只是徒增回归面 |
| "两条独立 `Adds` 并行发出" | 它们之间本来就没有屏障（v439 已清空），V 流水顺序执行 ⇒ 已经是最并发形态 |

---

## 5. 预期账（两档，全部 `[UNVERIFIED]`）

换算尺（两个都在本仓文档里，互相不解释，都给）：
- **A 尺**（`FIXED_COST_MINING.md` §1）：c4 每核 **4000 对**，`1 cyc/对 = 2.105 µs`，每对预算 **747 cyc**。
- **B 尺**（题面给的每对 1 266 cyc）：等价于每核 **2360 对**，`1 cyc/对 = 1.24 µs`。

| 档 | 构成 | Δcyc/对 | Δµs（A 尺） | Δ% of c4 | c4 预期 |
|---|---|---|---|---|---|
| **乐观** | P3 全效（`b=40 cyc`，每对省半条）+ P1 + P2 | −20 | **−42** | −2.7% | **1530** |
| **保守** | P3 半效（`b=10 cyc`）+ P1 + P2（≈0） | −5 | **−10.5**（B 尺 −6） | −0.7% | **1562** |

- 判分影响：`FIXED_COST_MINING.md` §0 的换算（c4 −8% ⇒ +0.08 均分）⇒ 本草案 **+0.01 ~ +0.03 均分**，**远低于 +0.5 的发炮门**。
- **c4 的可测性没问题**：第 167 炮同字节复燃给出 c4 噪声 **±0.02%（±0.25 µs）** ⇒ −10 µs 也在分辨率之上；问题是"值不值一发"，不是"读不读得出"。
- **c3 别指望**：c3 的 ms 级噪声 **±2.4%**（同上），本草案在 c3 上的预期 ≤2%，读数会被噪声吞掉。

### 如果要把 `b` 这个数一次钉死（可选，需要一次"负向测量发炮"）

把 v439 原样 +**一道** `PipeBarrier<PIPE_V>()` 插进 L1197 与 L1207 之间（`Add(d2,…)` 之后、`CompareScalar` 之前），发一发：
`b = (c4_新 − 1572.4) / 4000 × 1900`（µs→cyc，A 尺）。**加屏障永不改语义**，所以这一发零 WA 风险，只烧一次额度。
- `b ≤ 2 cyc` ⇒ 同步线**永久关闭**，本文件 P3 直接作废，把精力全押到清单 §5.2 的写端/造表；
- `b ≥ 20 cyc` ⇒ P3 的乐观档成立，值得和别的 hunk 打包；
- 这是本项目第 167/172 炮用过的同一手法（"同字节两发定价"），仪器已标定，能读出来。

---

## 6. 边界自检

| 项 | 状态 |
|---|---|
| 改内核源码 | **0 行**（`radius.cpp` md5 仍是 `8A666E12A018C94AF7FB0790CA85CE96`） |
| 新建 `ops/` 包 | **无**（`tightloop` 在 v440 上改同一文件，本文件只提供文本，不落地） |
| 触碰 `RadiusScanQuery` / 写端 / host / tiling / `v373-ntab` / `data/` / `tools/` / `docs/` / `handoff/ours/` | **无** |
| 新增文件 | 仅 `BARRIER_INVENTORY.md` + 本文件（都在 `build/research/stallhunt/`） |
| 声称"实测" | **无**。全部带 `[UNVERIFIED]` + 依据 + 反证条件；引用的读数都标注了"本仓既有台账/既有 devlab 脚本" |
