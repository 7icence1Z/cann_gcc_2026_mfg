# -*- coding: utf-8 -*-
"""生成 v530-allhit511 = v511-f2cast + 饱和快路（唯一变量）。

基线选择（04:45 定）：v511 是今晚最好的一发（同刻 tbest 下 24.395），
而 `tab2x`(−1.81) 与 `sure+nodup`(−1.50，主罚在 c6 +7.7%) 都是下坡
⇒ 快路必须接在 **v511** 上，不许接在 v528/v529 那种负地基上。
"""
import io
import os
import hashlib
import shutil

SRC = r"ops\radius\v511-f2cast"
DST = r"ops\radius\v530-allhit511"

ANCHOR = "                for (int64_t r = 0; r < nh && cntq < kk; ++r) {"
FAST = """                // [v530] saturation fast path: when every compared lane of the block hits and
                //   ignSame is off, the compaction is the identity (sel[r]/(DD*4) == r), so the UB
                //   read + the integer divide + the ignSame test can all be skipped.
                //   `nh >= al` can only hold when nvu == al (nh <= nvu <= al) => r < al never
                //   runs past the compared lanes. Everything else (order, slot index, cntq,
                //   end-of-query bookkeeping) is byte-identical to the slow path.
                if ((!a.ignSame) && (nh >= (int64_t)al)) {
                    const int64_t iq = qbase + q;
                    for (int64_t r = 0; r < (int64_t)al && cntq < kk; ++r) {
                        RadiusPut2(sk, a, iq * kk + cntq, iq, nbase + r, a0, b0, a1, b1);
                        ++cntq;
                    }
                } else
"""

if os.path.isdir(DST):
    raise SystemExit("target already exists: " + DST)
shutil.copytree(SRC, DST)

kp = os.path.join(DST, "op_kernel", "radius.cpp")
s = io.open(kp, encoding="utf-8").read()

n = s.count(ANCHOR)
if n != 1:
    shutil.rmtree(DST)
    raise SystemExit("anchor count = %d (want 1)" % n)

s = s.replace(ANCHOR, FAST + ANCHOR)
io.open(kp, "w", encoding="utf-8", newline="\n").write(s)

notes = u"""# v530-allhit511

**血统**：`v511-f2cast`（今晚基准，同刻 tbest 下衍生均分 **24.395**，8/8 Pass）**逐字节复制**，
只插入一段饱和快路。本包 **sid = 未发**。

## 唯一变量

`op_kernel/radius.cpp` 的 `RadiusGridScan` 内层命中循环（插入 10 行、删除 0 行）：

```
for (r < nh && cntq < kk) { g = nbase + sel[r]/(DD*4); if (!ignSame||g!=i) { RadiusPut2(...); ++cntq; } }
```
之上插入：
```
if ((!a.ignSame) && (nh >= al)) { for (r < al && cntq < kk) { RadiusPut2(..., nbase + r, ...); ++cntq; } } else
```

**为什么等价**：`nh <= nvu <= al` 恒成立，故 `nh >= al` 只能在 `nvu == al` 时成立，
此时「掩码全 1」⇒ 压实是恒等映射 ⇒ `sel[r]/(DD*4) == r`（r < al = nvu，不越界）。
`ignSame` 关时慢路里的 `g != i` 判断也恒真。顺序、槽号、`cntq`、`qfl`、`remain` 收尾全部逐字不变。

## 为什么接在 v511 上（而不是 v528/v529）

同刻 tbest 复算（`build\\_cmp_night.py`）：
`v511 = 24.395`、`v518 = 24.315`、`v512 = 23.750`、`v528 = 22.888`、`v520-tab2x = 22.584`。
`sure+nodup` 在 c3/c4/c5 上的效应**全在噪声内**（c4 −0.04%、c5 +0.13%、c3 +1.0%），
但 **c6 +7.7%**（421.570 → 454.029，c6 噪声 ±0.40%）⇒ 净负 −1.50。
⇒ 快路必须建在 **v511** 上，任何负地基都会污染读数。

## 预期与判据（反证条件）

| 格 | 若 c3/c4 真的饱和 | 若完全不饱和 |
|---|---|---|
| c3（71.146） | ≤ 67.6 µs（≥−5%） | ±1%（噪声内） |
| c4（1332.853） | 按命中密度，−1%~−10% | ±0.1% |
| c6（421.570） | 命中密集 ⇒ 明显下降 | ±0.5% |

只要 **c3 掉 ≥5%** ⇒ 饱和真实、取值段确实是 c3 的可见成本；
**c3 与 c6 都不动** ⇒ 判题形状下向量扫极少饱和，本机制作废（不要重发）。
"""
io.open(os.path.join(DST, "NOTES.md"), "w", encoding="utf-8", newline="\n").write(notes)

b = io.open(kp, "rb").read()
print("kernel -> %d B  md5 %s" % (len(b), hashlib.md5(b).hexdigest().upper()))
print("lines +%d" % (s.count("\n") - io.open(os.path.join(SRC, "op_kernel", "radius.cpp"), encoding="utf-8").read().count("\n")))
