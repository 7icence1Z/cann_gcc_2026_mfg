# -*- coding: utf-8 -*-
"""回填 v2409-pE 的 NOTES §8（真实本机证据）。"""
import io

P = 'ops/radius/v2409-pE/NOTES.md'
s = io.open(P, encoding='utf-8', newline='').read()
START = '## §8 本机证据'
END = '## §9 交付自检'
i = s.index(START)
j = s.index(END)

EV = """## §8 本机证据

**（本机 g++ shim ≠ 判题机：以下只证「语义/结构/次数」，不证任何 µs。时间一律 `[UNVERIFIED]`。）**

| 检查 | 命令 | 结果 |
|---|---|---|
| **golden 34/34 逐字节** | `python -B build/v2202_suite/run_suite.py v2409-pE` | **`用例 34/34 PASS`、`RESULT: PASS`**；其中 **闸开**的两条 `csr-c4-d2k64-f32`(`n=16385`) 与 `csr-c4-n24k`(`n=24576`, `m=1280`) 全部逐字节相同 ⇒ **幂等写的前提成立** |
| 同门禁基线对照 | `… run_suite.py v2335-us4-fma` | `34/34 PASS`（同一会话、同一 shim；两包唯一差异是本发的三处插入） |
| **c4 复跑自证** | `python -B build/laneprobe.py v2409-pE` | `PASS`，lane **44 285 140** vs 基线 **28 919 700** ⇒ **+15 365 440（+53.1 %）** |
| **c6 逃逸侧零副作用** | 同上 | `PASS`，lane **15 156 912** 与基线**逐字相同**；`poolg=2` 不变 ⇒ 闸关时与父包逐字节同构 |
| **池只排一遍** | 同上 | c4 `poolg` = **1047**（= 基线）、`spok` = 1047 ⇒ `RadiusSortPoolG` **没有**被复跑（符合 §2 口径） |

### §8.1 "复跑真跑了两遍"的定量自证

`lane` 只增 **53.1 %**，而如果整条阶段 5 被复跑，增量应接近 100 %。两个数一起看才能定位：

- 基线 c4 全核 lane = 28 919 700 ⇒ 每核 722 993 lane（`÷40`）。判题 c4 wall = 763 875 cycle/核
  ⇒ 本机 lane 计数与 cycle 的**经验比** ≈ 1.057 lane/cycle（这是**本包的拟合**，不是定律）。
- 本包 lane = 44 285 140 ⇒ 每核 1 107 129 lane ⇒ **增量 384 136 lane/核**，即"一遍查询机身"。
- ⇒ 查询机身占全核 lane 的 **53.1 %**；剩下 46.9 %（池装填 DMA + `RadiusSortPoolG` + 阶段 2/3 序言 +
  写回固定项）**一份没多**。这正是 §2 的口径，说明插入点选对了。

⚠️ **量级参照（不是预测）**：若判题机的"每 lane 成本"与本机 lane 计数同比例，
则 `Δ ≈ 384 136 × 1.057 ≈ 406 000 cycle ≈ +225 µs`（1.8 GHz）。
⇒ 此时 c4 ≈ 647 µs、`Δ/T5` 会明显 > 0.8 ⇒ 读作"纯吞吐"。
**若判题读数远小于此（例如 Δ ≈ 50 µs），那反而是更有价值的结果**：说明两遍查询在流水上大幅重叠。
两种结果都能判读，这就是本发设计的目的。

### §8.2 本机**不能**回答的事

1. **Δµs 本身**：本机 shim 没有 `DataCopyPad`/`GatherMask` 的真机时序模型，`lane` 也不是时间。
2. **`T5`（一遍阶段 5 的绝对价）**：要靠 lead 的 `v2394-c4stage5` 判题读数。
3. **34/34 全绿的局限**：本地门禁只覆盖"输出对不对"；本发恰恰要求输出**必须对**
   ⇒ 门禁对本发**有**校验力（PASS 型仪器），这一点比 pA–pD（要求输出错）强。

"""
s = s[:i] + EV + s[j:]
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
b = io.open(P, 'rb').read()
assert b'\r\n' not in b and not b.startswith(b'\xef\xbb\xbf')
bad = [c for c in b.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t']
assert not bad, bad
print('NOTES', len(b), 'B')
