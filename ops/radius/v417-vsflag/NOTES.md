# v417-vsflag —— 第 187 炮：把 `PIPE_ALL` 换成定向 `V_S` 握手

- **血统**：`ops/radius/v373-ntab`（内核 md5 `7CB9B829557423C8F0D011D845853ACA`），整目录复制后只改一处。
- **唯一变量**：`op_kernel/radius.cpp` L1179
  `PipeBarrier<PIPE_ALL>();`（V(GatherMask) 写完 → 标量读 sel）
  → `SetFlag<HardEvent::V_S>(0); WaitFlag<HardEvent::V_S>(0);` + 5 行注释。
- 其余逐字节同 v373；**UB 布局、块宽、DMA 次数、语义全部不动**（不是"加东西"，是"换同步原语"）。

## 1. 为什么这一发最便宜

- 需要保证的**只有一件事**：`GatherMask` 写完 `sel`（V 流水）→ 下一行标量 `selv` / `sel.GetValue()`（S 流水）读到。
  `PIPE_ALL` 把 V/S/MTE2/MTE3 全部互锁，超出需要的范围。
- **同文件 L647–L648 已用 `SetFlag<HardEvent::V_S>(0); WaitFlag<HardEvent::V_S>(0);` 做同一件事**
  （`WholeReduceMax` 写完、标量 `gg.GetValue()` 读），且该形态在向量门控臂里**真机 8/8 Pass**。
- 这条同步每 (查询, 块) 走一次 ⇒ 按 `mine-shape` 反解（每对固定 136 cyc，其中屏障是最大项），
  预期 **−5% ~ −22%**；按 `mine-fixed` 的屏障定价（15–30 cyc）预期 **−84 µs（−5.4%）**。

## 2. 预期

- c4 **−5% ~ −20%**（−80 ~ −310 µs），c3/c5/c6 同向（这是**每 lane / 每对**量，不是块数），c1/c2/c7/c8 ±3 µs 噪声。
- **均分预期 +0.05 ~ +0.6**。中心押 +0.2（mine-fixed 的定价）到 +0.45（mine-shape 的定价）。

## 3. 读法（预登记）

| 真机读数 | 判决 |
|---|---|
| c4 −8% 以上 | 屏障定价取高值 ⇒ 立刻做 C2：删 L1167（与 L1176 相邻重复、中间零指令），并外提 `qy` 标量读 |
| c4 −2% ~ −8% | 屏障真的存在但便宜 ⇒ 只再做 C2，之后这条线关闭 |
| c4 持平（±2%） | 全流水线屏障在该 ICore 上近乎免费 ⇒ **屏障线关闭**，转算法侧（带筛 / NB） |
| **WA** | `selv` 的标量状态路径确实需要全屏障 ⇒ 退成 `PipeBarrier<PIPE_V>(); SetFlag/WaitFlag<V_S>` 再发一次 |
| RE | 同步原语形态不合规 ⇒ 直接封这条线 |

## 4. 读数（发射后回填）

- sid：**未发**
- 门禁：`build\_suite_vec.py v417-vsflag` ⇒ **29/29 PASS**
