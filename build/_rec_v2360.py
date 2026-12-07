# -*- coding: utf-8 -*-
"""Record the v2360-uspipe negative verdict into both uspipe packages' NOTES.

Judge reading (sid 6b1247e285ad43bbe0e2819a, 2026-12-04T12:56:02):
  c1 7.610 -> 7.704 (+0.094)   c7 7.217 -> 7.978 (+0.761, +10.5%)
  control cells (structurally untouched by this package):
  c2 7.053 -> 6.710 (-0.343)   c8 7.377 -> 6.941 (-0.436)
Both pre-registered refutation clauses fired (c1 >= 7.61, c7 >= 7.22).

Run: python -X utf8 -B build/_rec_v2360.py
"""
import hashlib
import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

BLOCK = """
## 判题判决（2026-12-04T12:56:02 发，sid `6b1247e285ad43bbe0e2819a`）

**8/8 Pass，衍生均分 36.83（基线 `v2335-us4-fma` = 38.83，**−2.00**）⇒ 判负，不采纳。**

| 格 | 基线 | 本发 | Δ | 本包是否触及 | 预登记 |
|---|---|---|---|---|---|
| c1 | 7.610 | **7.704** | **+0.094** | 是 | 兑现 ≤7.23 · **反证 ≥7.61 ⇒ 反证兑现** |
| c7 | 7.217 | **7.978** | **+0.761 (+10.5 %)** | 是 | 兑现 ≤6.86 · **反证 ≥7.22 ⇒ 反证兑现** |
| c2 | 7.053 | **6.710** | −0.343 | **否**（D=2，结构不变） | 对照 |
| c8 | 7.377 | **6.941** | −0.436 | **否**（D=2，结构不变） | 对照 |

### 判决为什么是硬的
- **两个对照格都变快了**（−4.9 % / −5.9 %），说明这一炮的窗口是**有利**的；处理格仍然变慢
  ⇒ **机制确实为负，不是窗口**。这是全仓第一发「对照格反向」的分辨设计成功案例。
- `build/uspipe_REPORT.md` 的 `c1 7.170 → 6.51`（+2.09 均分）**被证伪**；
  `build/pricejudge_REPORT.md`（−2.0~−3.0，中心 −2.6，置信 0.85）与
  `build/gathunt_REPORT.md` §5.2（−1.5~−3.0，与 `v1460` 同形）**判对**。
- **同形负结果的第二次复现**：`v1460` 在 `RadiusGridScan` L1072–1074 上同样的 `Gather`→`GatherMask`
  换法也是负的。⇒ **该换法在 D=3 上不存在正收益，族关闭。**

### ★ 派生事实（比这一炮本身值钱）
`uspipe_REPORT` **自己预登记的条款**兑现：
> 「若 c1 变动 < 0.10 µs，则 `Gather` 在判题机上不是 1.19 cycle/lane ⇒ `FACTS §49.1` 作废，
> `prep` 主项改判为 L2508 的 `MTE2_V` 同地址 DMA 串行（20 个核读同一份 `x`）。」

实测 `c1 Δ = +0.094 < 0.10` ⇒ **该条款生效**：
1. **`FACTS §49.1` 的 `Gather` 1.19 cycle/lane 作废**，不许再引用。
2. **`prep` 的主项从「解交错」改判为「同地址 GM 读冲突」** —— 20 个核同时读**同一份** `x`
   （`RadiusSmallDirect` L2447 `DataCopy(raw, gx, nf8)`）。
3. 与官方文档一致（`AGENTS §4(e)`）：「同地址访问冲突：多个核同时访问相同内存地址时**可能发生冲突，
   导致额外的时延**」。
4. ⇒ **下一个点：按核错开读块顺序（modulo 轮转），不改语义、只改时间相关**。
   若 `prep` 的 1.381 µs 里确有同地址冲突成分，这一改可以直接打掉它的一部分 ——
   这是 µs 四格唯一现存的、非算术的、shape 无关的杠杆。

**禁止再提「`Gather`→`GatherMask` 在 D=3 上能赚」。**
"""

TARGETS = [
    "ops/radius/v2360-uspipe/NOTES.md",
    "ops/radius/v2424-uspipe-fix/NOTES.md",
]


def main():
    for rel in TARGETS:
        p = os.path.join(ROOT, rel)
        if not os.path.exists(p):
            print("SKIP (missing):", rel)
            continue
        raw = io.open(p, "rb").read()
        t = raw.decode("utf-8").replace("\r\n", "\n")
        if "6b1247e285ad43bbe0e2819a" in t:
            print("SKIP (already recorded):", rel)
            continue
        t = t.rstrip("\n") + "\n" + BLOCK
        out = t.encode("utf-8")
        io.open(p, "wb").write(out)
        assert b"\r\n" not in out
        print(
            "%-44s %8d -> %8d B  md5=%s"
            % (rel, len(raw), len(out), hashlib.md5(out).hexdigest())
        )
        print("   bytes+%d  lines+%d  bare_CR=%d  FFFD=%d"
              % (len(out) - len(raw), out.count(b"\n") - raw.count(b"\n"),
                 out.count(b"\r"), out.count(b"\xef\xbf\xbd")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
