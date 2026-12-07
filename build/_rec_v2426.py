# -*- coding: utf-8 -*-
"""Record the v2426-contendstagger verdict + the small-DataCopy descriptor price.

Judge reading (sid 6b124fa485ad43bbe0ff9447, 2026-12-04T13:29:08):
  c1 7.170 -> 8.704 (+1.534, +21.4%)   <- refutation clause (>=7.61) FIRED
  c8 6.917 -> 7.317 (+0.400, +5.8%)
  c7 7.177 -> 7.397 (+0.220)
  c2 6.683 -> 6.673 (-0.010)  <- CONTROL, held flat => window neutral
  ms four: -0.9% ~ +1.0%, all flat
  mean 36.53 (baseline 38.83)

Derived permanent price: 7 extra small DataCopy descriptors cost 1.534 us
=> 0.219 us per extra descriptor ~ 394 cycles, i.e. 5.4x the "1 op = 73 cycle"
figure. Do not split DMAs on the us path.

Run: python -X utf8 -B build/_rec_v2426.py
"""
import hashlib
import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

BLOCK = """
## 判题判决（2026-12-04T13:29:08 发，sid `6b124fa485ad43bbe0ff9447`）

**8/8 Pass，衍生均分 36.53（基线 `v2335-us4-fma` = 38.83，−2.30）⇒ 判负，不采纳。**

| 格 | 基线 | 本发 | Δ | 本包是否触及 | 预登记 |
|---|---|---|---|---|---|
| **c1** | 7.170 | **8.704** | **+1.534 (+21.4 %)** | 是 | 兑现 ≤7.23 · **反证 ≥7.61 ⇒ 反证兑现** |
| c8 | 6.917 | 7.317 | +0.400 (+5.8 %) | 是 | 反证 ≥7.38 未过，但方向为负 |
| c7 | 7.177 | 7.397 | +0.220 (+3.1 %) | 否（走 `RadiusGridScan`） | 漂移 |
| **c2（对照组）** | 6.683 | **6.673** | **−0.010** | **否**（`segA=false` 挡在 L2330） | **对照成立** |
| c3 | 64.311 | 64.111 | −0.31 % | 否 | 平 |
| c4 | 422.002 | 417.882 | −0.98 % | 否 | 平 |
| c5 | 196.424 | 199.671 | +1.65 % | 否 | 平 |
| c6 | 187.501 | 185.837 | −0.89 % | 否 | 平 |

### 判决为什么是硬的
**对照组 c2 逐位不动（−0.010 µs）⇒ 这一炮的窗口是中性的**，c1 的 +1.534 µs 是**真机制代价**，
不是窗口。这是继 `v2360-uspipe` 之后第二个「对照格反向验证」成功的设计。

### ★★★ 派生出的永久价格（**比这一炮本身值钱**）
点 DMA 原本是**一条** `DataCopy(raw, gx, nf8)`（fp32 L2446–2447，fp16 L2441–2442），
`nf8 = ((n*DD)+7)&~7`，`n ≤ 2048 ∧ D ≤ 3 ⇒ ≤ 6144 float = 24 KB`，20 个核发出**逐位相同**的一串地址。
本包把它切成 `kb=8` 块（3 KB/块）× 8 条，起始块按 `cst = bid % 8` 轮转。

**实测：7 条额外描述符 ⇒ +1.534 µs ⇒ 每条额外小 `DataCopy` ≈ 0.219 µs ≈ 394 cycle。**
（按 1.8 GHz 折：0.219e-6 × 1.8e9 = 394.2 cycle。）
**这是「1 op = 73 cycle」的 5.4 倍** —— 小 DMA 的单价必须用 **394 cycle/条**，不许用 73。

### 这条价格关掉的两条线
1. **同地址 GM 读冲突不可回收**：把 20 核的同一串地址错开，只换来 7 条描述符的开销，
   冲突项测不出来 ⇒ `prep = 1.381 µs` 是**纯结构性的**（造表 0.798 + 点 DMA + y DMA ≤ 0.583）。
2. **µs 四格的 `prep` 线永久关闭**。此前 `v2423-cap10`（前提证伪）、`v2415-armclass`（−0.93 纯窗口）、
   本包（−2.30）三次独立尝试全负 ⇒ **c1/c2/c7/c8 的机身与 `prep` 没有任何可摘的部分**。

### 顺带确认的一条 API 事实
`fa.bn` / `fa.bid` 在**入口快路原本从不赋值**（本包在 L6104–6105 补了 2 行才让轮转生效）
⇒ 以后任何依赖「核号 / 块号」的入口侧设计，必须自己补这两个字段，否则 20 核全读第 0 块、轮转静默失效。

**禁止再提「按核错开 GM 读顺序能省 `prep`」；禁止在 µs 路径上把一条 DMA 拆成多条。**
"""

TARGET = "ops/radius/v2426-contendstagger/NOTES.md"


def main():
    p = os.path.join(ROOT, TARGET)
    if not os.path.exists(p):
        print("MISSING:", TARGET)
        return 1
    raw = io.open(p, "rb").read()
    t = raw.decode("utf-8").replace("\r\n", "\n")
    if "6b124fa485ad43bbe0ff9447" in t:
        print("SKIP (already recorded)")
        return 0
    t = t.rstrip("\n") + "\n" + BLOCK
    out = t.encode("utf-8")
    io.open(p, "wb").write(out)
    assert b"\r\n" not in out
    ctrl = [c for c in out.decode("utf-8") if ord(c) < 0x20 and c not in "\n\t"]
    assert not ctrl, ctrl[:5]
    print("%-42s %7d -> %7d B  lines=%d  md5=%s"
          % (TARGET, len(raw), len(out), out.count(b"\n"), hashlib.md5(out).hexdigest()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
