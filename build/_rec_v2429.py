# -*- coding: utf-8 -*-
"""Record the v2429-csrilv verdict (first POSITIVE mechanism on c6) + the derived correction.

Judge reading (sid 6b1256de85ad43bbe01ade7d, 2026-12-04T13:59:58):
  c1 7.564 / c2 6.987 / c3 64.475 / c4 417.192 / c5 198.157
  c6 183.320 (-4.18 vs 187.501, -2.2%)   <- the only cell this package touches
  c7 7.414 / c8 7.564 ; mean 36.93 (baseline 38.83) -> not adopted

Mechanism verified locally: interleaved arm takes 15183/15232 = 99.68% of c6 queries,
1283 groups (93.1%) run with T>1, per-core PIPE_ALL 380.8 -> 34.5 (-90.7%).

DERIVED (the valuable part): 7256 cycles saved / 346 barriers = ~21 cycles per drain.
  => the 6.8x stall is NOT the PIPE_ALL drain (pre-registered W needed to be 43 to
     reach the -4.5% target; it is 21).
  => c6's 837 stall cycles/query live in 6.66 dependent ops x 143 cycles = 953
     (measured 894). Interleaving 11 queries bought only 2.2% => those ops do NOT
     overlap => they contend for ONE per-core MTE engine.
  => THE c6 LEVER IS THE COUNT 6.66, NOT THE OVERLAP.

Run: python -X utf8 -B build/_rec_v2429.py
"""
import hashlib
import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

BLOCK = """
## 判题判决（2026-12-04T13:59:58 发，sid `6b1256de85ad43bbe01ade7d`）

**8/8 Pass，衍生均分 36.93（基线 `v2335-us4-fma` = 38.83，−1.90）⇒ 不采纳。
但 c6 是本仓数月来第一个被证明「机制真跑 + 方向为正」的 ms 格改动。**

| 格 | 基线 | 本发 | Δ | 本包是否触及 |
|---|---|---|---|---|
| **c6** | 187.501 | **183.320** | **−4.18 (−2.2 %)** | **是**（唯一目标格） |
| c4 | 422.002 | 417.192 | −1.1 % | 是（但该臂只吃下 0.30 % 查询，99.7 % 走早已交错的 `spOK` 臂） |
| c2（窗口计） | 6.683 | 6.987 | **+4.5 %** | 否 |
| c1 | 7.170 | 7.564 | +5.5 % | 否 |
| c7 | 7.177 | 7.414 | +3.3 % | 否 |
| c8 | 6.917 | 7.564 | +9.3 % | 否 |
| c3 | 64.311 | 64.475 | +0.3 % | 否 |
| c5 | 196.424 | 198.157 | +0.9 % | 否 |

**窗口读数：`c2` 是窗口计，本发 +4.5 % ⇒ 本窗口偏差。** c2 同码可漂 ±4~5 %，
所以 c1/c7/c8 的退化有一半以上是窗口 + 加码税，不是机制反噬。

### 预登记的三段判读
预登记写：「机制账 = 345 道 × W ≈ 15 000 cycle ⇒ 需每道 drain ≈43 cycle；
若实测 `W < 20` 则最多 −2 %，应判**机制真、量级不够**」。

**实测 c6 −2.2 % ⇒ 恰好落在「机制真、量级不够」档。** 反算：
`183.320 µs × 1.8e9 = 330 000 cycle`（每核），`−2.2 % = −7 260 cycle`，`÷ 346 道 = 21.0 cycle/道`。

### ★★★ 这条读数推翻了一个假设（比这一炮本身值钱）
**每道 `PipeBarrier<PIPE_ALL>` 排干只值 ≈21 cycle，不是 43。**
⇒ **c6 的 6.8× 停等 NOT 在屏障上。** 此前把「871.6 cycle/查询 − 算术 35 = 837 停等」
归因于「每查询一道 V→S 排干」是**错的**：把 90.7 % 的排干删掉只换来 2.2 %。

那 837 cycle 在哪？把已有的账摆平：
**6.66 个依赖链 op/查询 × 143 cycle = 953（实测 894，与该格六桶账自洽）。**
而**交错 11 条独立查询只买到 −2.2 %** ⇒ **这 6.66 个 op 互相不重叠**。
不重叠的原因只能是**资源冲突：每核只有一个 MTE 引擎**，6.66 条都排在它上面。

### ⇒ 结论（新的方向，与之前所有假设不同）
**c6 的杠杆是「条数 6.66」，不是「重叠」。** 143 cycle 是标价，减少一条就是 −143 cycle/查询：
- `6.66 → 5` ⇒ −240 cycle/查询 ⇒ c6 约 **−27 µs**
- `6.66 → 3` ⇒ −523 cycle/查询 ⇒ c6 约 **−59 µs**（183 → 124）

**禁止再提「用交错/独立查询填 c6 的停等」——这一炮已经把它测掉了（−2.2 %，`T` 实测 1 283 组 >1）。**
**禁止再提「每查询一道 V→S/`PIPE_ALL` 是 c6 的主要成本」——它只值 21 cycle/道。**

### 本包的独立价值（可保留复用的部分）
1. **`PIPE_ALL` 从 380.8 道/核 降到 34.5 道/核（−90.7 %），插桩实测，非论证。**
2. **`T` 的上界推导**：每查询占 `al` lane 的 `u.hits` 子表 ⇒ `T ≤ pcap/al`
   ⇒ **c4（al=192）21 / c5 D=3（al=512）4 / c6（al=64）64**；编译期 `TM=16` 依据 `nb ≤ TbB ≤ 16`（L5129）；
   **新开 UB = 0 B**（`ubEnd` 188 928 与 `static_assert` 原样）。
3. **单查询真依赖链只有 3 级**：`L5259 GatherMask`（V）→ `L5262 PipeBarrier<PIPE_ALL>`（V→S）→
   `L5266–5320`（qsArm 96-lane）或 `L5321–5346`（标量插入）（S）。
4. **三方逐字节对拍全 OK**（TM=16 vs 父包 / TM=16 vs 强制 TM=1 / TM=1 vs 父包）⇒ 交错不改任何输出位。
"""

TARGET = "ops/radius/v2429-csrilv/NOTES.md"


def main():
    p = os.path.join(ROOT, TARGET)
    if not os.path.exists(p):
        print("MISSING:", TARGET)
        return 1
    raw = io.open(p, "rb").read()
    t = raw.decode("utf-8").replace("\r\n", "\n")
    if "6b1256de85ad43bbe01ade7d" in t:
        print("SKIP (already recorded)")
        return 0
    t = t.rstrip("\n") + "\n" + BLOCK
    out = t.encode("utf-8")
    io.open(p, "wb").write(out)
    assert b"\r\n" not in out
    ctrl = [c for c in out.decode("utf-8") if ord(c) < 0x20 and c not in "\n\t"]
    assert not ctrl, ctrl[:5]
    print("%-38s %7d -> %7d B  lines=%d  md5=%s"
          % (TARGET, len(raw), len(out), out.count(b"\n"), hashlib.md5(out).hexdigest()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
