# -*- coding: utf-8 -*-
"""生成 ops/radius/v317-singlex —— 第 128 炮：`bx == 1`（单 x 批）时也走批结构，`b >= bx` 整段留空。

单变量：`SetTiling` 里
    args_.seg = (td.bx > 1u);
 -> args_.seg = (td.bx > 1u) || (td.by > 1u);
其余整字节沿用 v314（含 else 分支 xe = 0，即 `b >= bx` ⇒ 扫描区间为空 ⇒ 全槽 (-1,-1)）。

为什么这不是"又来一发猜"：本地 covermatrix 矩阵**能表达 bx != by**（旧 519 条里 bx == by 是 519/519），
`case0117`（bx=1, by=2, px=[0,64], py=[0,2,3]）在本门下由 FAIL 变 PASS，178 条矩阵 140 -> 144、
**零回归**。真正的证据链在 NOTES.md §6。
"""
import io
import os
import shutil

SRC = 'ops/radius/v314-padempty'
DST = 'ops/radius/v317-singlex'

OLD = """        args_.seg = (td.bx > 1u);"""
NEW = """        // [v317] seg 门从 `bx > 1` 放宽成 `bx > 1 || by > 1`（其余全部沿用 v314）。
        //   动机 = 用户判定「TP1 与 TP8 用一套代码、TP2–7 另一套」：TP1/TP8 的共同点是**只有一个 x 批**。
        //   用例 1（bx=by=1）两条件都假 ⇒ seg 仍关 ⇒ **逐字节构造性不动**（它的 Pass 不靠这次改动）。
        //   bx > 1 的用例（TP2–7）第一项已真 ⇒ 门的值不变 ⇒ 也不动。
        //   唯一会变的输入 = `bx == 1 && by > 1`：v314 下 seg=false ⇒ 全部查询走全量扫；
        //   本门打开后 b 才被真正用到：b == 0 的查询窗口 = [px[0], px[1]) = [0, N) ⇒ 与全量扫逐位同；
        //   b >= 1 的查询落进"不存在的 x 批" ⇒ b >= bx ⇒ 走 else（v314 的 xe = 0）⇒ 整段 (-1,-1)。
        //   ⇒ 这不是新语义，是题面 L279 那条「bx > 1 且 b < bx 才扫」在 bx==1 上的自然闭合；
        //     v314 只是把 `bx == 1` 整段短路了，于是这个维度被整批跳过。
        args_.seg = (td.bx > 1u) || (td.by > 1u);"""


def rd(p):
    t = io.open(p, encoding='utf-8', newline='').read()
    assert '\r\n' not in t, p
    return t


def wr(p, t):
    assert '\r\n' not in t, p
    bad = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
    assert not bad, (p, bad)
    os.makedirs(os.path.dirname(p) or '.', exist_ok=True)
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(t)


if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
os.remove(os.path.join(DST, 'NOTES.md'))
os.remove(os.path.join(DST, 'README.md'))

p = os.path.join(DST, 'op_kernel', 'radius.cpp')
src = rd(p)
assert src.count(OLD) == 1, '锚点不唯一/不存在：%d' % src.count(OLD)
wr(p, src.replace(OLD, NEW))
print('radius.cpp：seg 门 bx>1 -> (bx>1 || by>1)（1 处）')

shutil.copyfile('ops/radius/v314-padempty/README.md', DST + '/README.md')

for rel in ('op_host/radius.cpp', 'op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
            'op_kernel/tiling_key_radius.h'):
    b = open(os.path.join(DST, rel), 'rb').read()
    assert b.count(b'\r\n') == 0, rel
    print('  OK %-28s bytes=%d' % (rel, len(b)))

NOTES = """# v317-singlex —— 第 128 炮（`bx == 1` 也走批结构；`b >= bx` 整段留空）

> **一句话**：把 `args_.seg` 的门从 `bx > 1` 放宽成 `bx > 1 || by > 1`。
> 这样 `bx == 1 && by > 1` 的用例（TP8 的候选形态）里，落进"不存在的 x 批"的查询才会**整段 `(-1,-1)`**，
> 与 golden 一致；`bx == 1 && by == 1`（用例 1）与 `bx > 1`（用例 2–7）**逐字节不动**。

## §1 现状（第 125 炮的基线 + 第 126/127 炮的两次否证）

[`../v314-padempty/`](../v314-padempty/NOTES.md)（第 125 炮）实测：用例 1–7 **全 `precision = 1`（Pass）**，
只剩**用例 8 读 `precision = 0.5`**（`37.221 µs`，与用例 1 的 `46.718 µs` 同档 ⇒ 小 shape）。

`0.5` 是精确一半 ⇒ 只需要一种几何：**一半查询整段归属反了**（那半 `2k·Q` 个元素全丢，另一半全对）。
第 126 炮（`v315-row0census`）把 row1 打成哨兵，读数是用例 **2** 掉 `0.5`、3–8 `Skipped`
⇒ 用例 8 的读数根本没回来（哨兵对用例 2 也生效）。
第 127 炮（`v316-beyondplain`，`b >= bx` 改走全量扫）用例 1–7 全 `1.0`、用例 8 **仍 `0.5`**。

## §2 第 127 炮的结论要收窄（这一条是本炮的起点）

`v316` 改的那一行在 `RadiusRunRange` 的 `if (a.seg)` 里，而 `a.seg = (bx > 1)`。
⇒ **`bx == 1` 的用例，`seg` 恒假，那一行根本不可达。**
所以"`by > bx` 这条轴已关闭"**只对 `bx > 1` 的用例成立**；`bx == 1 && by > 1` 这个组合
从来没有任何一发碰过（v314 在 `bx == 1` 时把整个批结构短路了）。

## §3 唯一变量（一行）

```cpp
// v314
args_.seg = (td.bx > 1u);
// v317
args_.seg = (td.bx > 1u) || (td.by > 1u);
```

`else` 分支保持 v314 的 `xb = 0; xe = 0;`（`b >= bx` ⇒ 扫描区间为空 ⇒ 全槽 `(-1,-1)`）。
**没有别的改动**，`op_host/radius.cpp`、两个 tiling 头、空槽填充 `(-1,-1)` 全部逐字节沿 v314。

## §4 为什么指向 `bx == 1`（三条独立理由）

1. **用户判定**：TP1 与 TP8 用同一套代码、TP2–7 用另一套 ⇒ TP1/TP8 的共同属性就是 **`bx == 1`**
   （TP1 实测 `bx = by = 1`，第 1 炮 `v215-bxby`；TP2 起必是多批 ⇒ `bx ≥ 2`）。
   若按"哪个属性把 1、8 与 2–7 分成两组"来特化，`bx == 1` 是唯一能把它们分开的形状量。
2. **本地唯一已知为错的格子**：`build/covermatrix/REPORT.md` §4.1「例 1」逐字记着
   `case0117`（`bx=1, by=2`，`px=[0,64]`、`py=[0,2,3]`）在本门下是 `got 2 want -1` ——
   **我们返回了一个本该是 `(-1,-1)` 的槽**。旧的 519 条用例集 **`bx == by` 是 519/519**，
   这条分支"连存在都无法表达"（`AGENTS.md` §0.0b）。⇒ 它是全仓唯一"已知错、且从未被真机打过"的分支。
3. **`0.5` 的算术**：`bx == 1 && by == 2` 且 `py` 把查询对半分（如 `py=[0, m/2, m]`）时，
   落在 y 批 1 的那一半查询 golden 整段 `(-1,-1)`、我们整段填满 ⇒ 那一半 `0` 分、另一半（窗口 `[0,N)` = 全量）满分
   ⇒ **`p = 0.5` 精确成立**，与 `E`、`K`、`D`、`dtype` 全部无关。

## §5 预期（预登记，发射前写死）

| 分支 | 读数 | 结论 |
|---|---|---|
| **P1** | 用例 8 → `precision = 1`（Pass） | `bx == 1 && by > 1` + 越界批留空 ⇒ **8/8 全通**，精度收工 |
| **P2** | 用例 8 仍 `0.5`（且 1–7 仍全 `1.0`） | TP8 不是 `bx == 1`（或 golden 对越界批不是留空）⇒ 这条轴关闭，下一发改打"越界批的另一种填法" |
| **P3** | 用例 8 变成 `0.5 < p < 1` | 越界批该填但填法不同（闭窗/后缀/钳末批）⇒ 占位已对上，只差窗口 ⇒ 下一发只换那个窗口 |
| **P4** | 某个中间用例（2–7）掉出 `1.0` | 那条用例其实是 `bx == 1 && by > 1` 且 golden 对该批**留空**已被我们踩到（v314 靠全量扫蒙对了）⇒ 立刻知道是哪一条，且改法本身方向正确 |

预登记只此四支，**不许事后补加**。

## §6 读法（怎么用这一发的读数）

- 先看用例 1 **是否仍 Pass**：`bx = by = 1` ⇒ 两个条件都假 ⇒ `seg` 仍关 ⇒ **构造性安全**。
  它若掉，说明包里不是单变量（先查生成物的 `seg` 行，而不是怀疑语义）。
- 再看用例 2–7：`bx > 1` ⇒ 门的值不变 ⇒ 应全 `1.0`。任何一条掉 ⇒ 进 P4。
- 用例 8：`1.0` ⇒ P1 收工；`0.5` ⇒ P2；`0.5 < p < 1` ⇒ P3，且 `p` 直接给出"哪一半对"
  （`p = 0.5 + r1/2`，`r1` = row1 元素正确率）。

## §7 门禁（发射前填）

| 项 | 结果 |
|---|---|
| S1 pack_gate | 待填 |
| S2 文件与字节 | 待填 |
| S3 相对基线变化 | 待填（期望：`op_kernel/radius.cpp` 只差 seg 那一行 + 注释） |
| S4 本地偏差 | 待填（期望与 v314 同数 `64/519`：旧 519 条 `bx == by` 恒成立 ⇒ 本门不可达） |
| S5 NOTES 声明 | 待填 |
| S6 实现语义 | 待填（期望 `wrap-attr-global-scan`，与 v314 同格） |

## §8 本地证据（这一发**有**本地仪器，与第 127 炮不同）

`build/covermatrix/run_matrix.py` 能把 `seg` 表达式当参数注入（`--seg-assign`），
且它的 178 条新矩阵**包含 131 条 `bx != by`** ⇒ 这条维度本地可见。实测（第 128 炮发射前）：

```
python -B build/covermatrix/run_matrix.py --kernel ops/radius/v314-padempty/op_kernel/radius.cpp \
    --cases build/covermatrix/cases/case0117.txt --seg-assign '(a.bx > 1)'
  -> FAIL bn=1/3/7/40  row=0 slot=10 (query 2, kth 0): got 2 want -1
python -B build/covermatrix/run_matrix.py --kernel ops/radius/v314-padempty/op_kernel/radius.cpp \
    --cases build/covermatrix/cases/case0117.txt --seg-assign '(a.bx > 1 || a.by > 1)'
  -> PASS
```

全 178 条矩阵（日志 `build/covermatrix/_run_old.txt` / `_run_new.txt`）：

| 门 | files | passed | failed |
|---|---|---|---|
| `(a.bx > 1)`（v314） | 178 | 140 | 38 |
| `(a.bx > 1 || a.by > 1)`（v317） | 178 | **144** | 34 |

逐条求差：**修好 4 条、回归 0 条**。修好的 4 条全部是 `bx == 1 && by > 1`：

| 用例 | hdr（N M D K ign dtype） | bx by | px | py |
|---|---|---|---|---|
| `case0010` | `4096 40 2 17 0 f32` | `1 3` | `[0,4096]` | `[0,14,27,40]` |
| `case0117` | `64 3 2 5 1 f32` | `1 2` | `[0,64]` | `[0,2,3]` |
| `case0123` | `4096 3 3 3 1 f32` | `1 3` | `[0,4096]` | `[0,2,3,3]` |
| `case0168` | `2 7 3 9 0 f32` | `1 3` | `[0,2]` | `[0,5,6,7]` |

剩下的 34 条是旧账（`sat` / `r ≥ 1e8` 两格，见 `build/covermatrix/REPORT.md` §4），本炮不碰。

> 诚实标注：covermatrix 的参考是 `hostsim.ref_run`（我们自己按题面写的），**不是** golden。
> 这一发不是"本地证明了 golden 也这么想"，而是**第一次让一个已知为错、且从未被真机打过的分支进入射程**。

## §9 台账（第 128 炮，发射后回填）

| 项 | 值 |
|---|---|
| 时间 | 待填 |
| sid | 待填 |
| 用例 1 | 待填（必须 Pass） |
| 用例 2–7 | 待填（必须全 1.0） |
| 用例 8 | 待填（→ §5 的哪一支） |
"""
wr(os.path.join(DST, 'NOTES.md'), NOTES)
print('NOTES.md 写入完成')
