# -*- coding: utf-8 -*-
"""Backfill v471-earprobe/NOTES.md with the entry-price reading."""
import io

P = r'D:\cann_gcc_2026_mfg\ops\radius\v471-earprobe\NOTES.md'
BLK = u"""
---

## 5. 真机读数（第 225 炮，2026-11-21 18:34:23）—— **入口 = 9.163 µs，占 c1 的一半**

| 项 | 值 |
|---|---|
| sid | `6b0173b085ad43bbe0c97450` |
| 判定 | **Wrong Answer**（设计如此：`return;` 早于一切写端） |
| c1 读数 | **9.163 µs** |
| 其余格 | Skipped（首格 WA ⇒ 只回传 c1） |

### 5.1 这是全项目第一次把 13 µs 的「入口」直接定价

| 量 | µs | 来源 |
|---|---|---|
| 现网 c1 全核 | 18.163 | v468（纪录包） |
| **入口（launch + tiling DMA + Init/SetTiling + `Process` 前置）** | **9.163** | **本炮** |
| ⇒ 我们的真实工作量（扫描 + 写端 + 造表） | **9.00** | 差值 |
| 榜首 c1 | 6.660 | 官方 `tbest` |

**三条判决：**

1. **预登记的两个分支都不是，实测落在中间偏上**（预登记写「3.6–5.5 ⇒ 入口论死；≥12 ⇒ +3~5 均分」）。
   实测 **9.163** ⇒ **入口占 c1 的 50.4%**，且**榜首的 6.660 比我们的「什么都不做」还快 2.5 µs**。
   ⇒ **「入口太贵」这条论成立，但贵不到「不可解释的 13 µs」；贵的是可以定位的那 9 µs。**
2. **可拿的上限被钉死了**（判题机真值，不是外推）：若入口降到榜首量级，c1 从 18.163 → 约 9.2 µs
   ⇒ 单格衍生分 28.8 → 56.0 ⇒ **均分 +3.4**。c2/c7/c8 同型 ⇒ **四格合计 +8~10 是全项目唯一的钱**。
3. **这也解释了 v469**（tiling 改成 12 次标量 GM 读反而 +4~7 µs）：那 9.2 µs 里 tiling 的份额很小，
   大头在 launch/派发/框架唤醒 —— 与 v385（编译实例数 −48.5 % 零收益）、v446（`noinline` `p00entry` −96.7 % 零收益）
   是同一个结论的第三、第四次独立证据。

### 5.2 下一步（今晚 910B 上做，0 判题额度）

这一发只给了一个总数 9.163，**没有给出它的内部构成**。devlab/910B 上要拆的六臂（同一 shape，逐臂只加一件事）：

| 臂 | 构造 | 差值含义 |
|---|---|---|
| F | 一进核 `return;`（不读 tiling） | launch + 派发 的底 |
| T | 读 tiling 后 `return;`（= 本炮） | F→T = tiling DMA 的价 |
| I | `op.Init/SetTiling` 后 `return;` | T→I = 结构体赋值/指针装填的价 |
| B | `Process()` 里参数算完、进扫描前 `return;` | I→B = `Process` 前置标量算术 |
| K | 造表 + `PipeBarrier` 后 `return;` | B→K = **造表**（ntab/2 次 SetValue）的价 |
| Q | 逐查询 y 装载后 `return;` | K→Q = 逐查询 GM 标量读的价 |
| 0 | 全核 | 0−T = 真实工作 |

另加一条**同字节重发 σ 标定**（20 次）：判题机单发分辨率只有 ±3 µs，本机 σ 必须知道，
否则「−2 µs」的机制在本机也读不出来。
"""
s = io.open(P, encoding='utf-8', newline='').read()
if u'## 5. 真机读数' in s:
    print('already')
else:
    io.open(P, 'w', encoding='utf-8', newline='').write(s.rstrip() + u'\n' + BLK)
    print('appended %d' % len(BLK))
