# -*- coding: utf-8 -*-
"""生成 ops/radius/v316-beyondplain —— 第 127 炮：越界批（b >= bx）改走「TP1 那条全量扫」。

单变量：`RadiusRunRange` 里 `seg` 开、但 `b >= bx` 的 else 分支
    xe = 0;      ->  xe = a.n;
于是这批查询拿到 xb=0、xe=n、xbe=0 ⇒ 与用例 1（seg=false）**逐字节同路**（plain 全量升序前 K）。
对 `by <= bx` 的用例，这一行根本不可达 ⇒ 逐字节 no-op（TP1 与 TP2–7 都不动）。
"""
import io
import os
import shutil

SRC = 'ops/radius/v314-padempty'
DST = 'ops/radius/v316-beyondplain'

OLD = """            } else {
                xb = 0;
                xe = 0;
            }"""
NEW = """            } else {
                // [v316] 越界批（b >= bx，只在 by > bx 时才可达）：**不再整段留空**，
                //   改成走「单批全量扫」= 用例 1 那条路径（xb=0、xe=n、xbe=0 ⇒ v313 关 ⇒ plain 全量升序前 K）。
                //   理由：TP1 与 TP8 用同一套代码；此分支对 by <= bx 的用例不可达 ⇒ 对 TP2–7 逐字节 no-op。
                //   安全性：扫描循环在 cnt == k 时早退 ⇒ 代价仍是 O(命中率^-1 · k)，不是 O(n) 全程。
                xb = 0;
                xe = a.n;
            }"""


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
print('radius.cpp：else 分支 xe = 0 -> xe = a.n（1 处）')

shutil.copyfile('ops/radius/v314-padempty/README.md', DST + '/README.md')

for rel in ('op_host/radius.cpp', 'op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
            'op_kernel/tiling_key_radius.h'):
    b = open(os.path.join(DST, rel), 'rb').read()
    assert b.count(b'\r\n') == 0, rel
    print('  OK %-28s bytes=%d' % (rel, len(b)))

NOTES = """# v316-beyondplain —— 第 127 炮（`b >= bx` 的越界批改走「TP1 那条全量扫」）

> **一句话**：把 `seg` 开、`b >= bx` 那个分支从「整段留空」改成「和用例 1 完全同路」的
> plain 全量升序前 K —— 按用户判定「TP1 与 TP8 用一套代码，TP2–7 用另一套」。

## §1 现状（第 125 炮定下的基线）

[`../v314-padempty/`](../v314-padempty/NOTES.md)（第 125 炮）实测：
用例 1–7 **全部 `precision = 1`（Pass）**，只剩**用例 8 读 `precision = 0.5`**。

`0.5` = 精确一半。判分逐元素、分母 `2E`（`E = m·k`）⇒ 能把 `p` 压到正好 `0.5` 的结构只有一种最自然：
**有一半的查询我们整段写的是 `(-1,-1)`，而 golden 把那半填满了**（那半 `2·k·Q` 个元素全丢，
剩下正好一半对得上）。⇒ 缺口不在"值"，在**"哪些查询该填"**。

## §2 唯一变量（一行）

`op_kernel/radius.cpp`、`RadiusRunRange` 里 `seg` 开且 `b >= bx` 的分支：

```cpp
} else {
    xb = 0;
    xe = 0;        // v314：整段不扫 ⇒ 全槽 (-1,-1)
}
```
```cpp
} else {
    xb = 0;
    xe = a.n;      // v316：与用例 1（seg=false）逐字节同路 ⇒ plain 全量升序前 K
}
```

`b >= bx` 只可能出现在 **`by > bx`** 的用例上（`b ∈ [0, by-1]`）。此分支对 `by <= bx` 的用例
**不可达** ⇒ 对 TP1（`bx = by = 1`、`m·k = 2400` ⇒ `seg` 恒关）与 TP2–7 都**逐字节 no-op**。
⇒ 这一发唯一可能变动的位置就是"有 `by > bx` 的那个用例"。

## §3 为什么指向 `by > bx`

- 用例 8 读 `0.5` 且时序 `37.2 µs`（和用例 1 的 `46.7 µs` 同档，是小用例）⇒ **小 shape 的结构缺口**；
- 用例 1（`bx = by = 1`）、用例 2/3（必是多批，`by ≥ 2`）都已被证明；
- 本地 519 条用例 **`bx == by` 是 519/519** ⇒ `by > bx` 这一维**本地从未覆盖**（`AGENTS.md` §0.0b）⇒
  缺口落在"从没被执行过的那条分支"上，是这类 `0.5` 最自然的解释；
- "越界批整段留空"这条规则**从来没被任何一发实测验证过**（它只是 `wrap` 语义格里的写法）。

## §4 预期（预登记，发射前写死）

| 分支 | 读数 | 结论 |
|---|---|---|
| **P1** | 用例 8 → `precision = 1`（Pass） | `by > bx` + golden 对该批**全量扫** ⇒ **8/8 全通**，本题精度收工 |
| **P2** | 用例 8 仍 `0.5` | 全场没有 `by > bx` ⇒ 缺口不在这条轴上（更可能是 `bx ≠ by` 的另一种填法 / 空批 / 同点集剔除） |
| **P3** | 某个中间用例掉出 `1.0` | 那个用例才是 `by > bx`，且 golden 确实对越界批留空（我们的旧假设对它成立）⇒ TP8 是另一条轴 |

预登记只此三支，**不许事后补加**。

## §5 读法（怎么用这一发的读数）

- 先看用例 1–7 **是否仍全 `1.0`**：这是"本改动只碰越界批"的机器证据（若任何一条掉，说明那条用例有 `by > bx`
  ⇒ 直接进 P3，立刻知道是哪一条）；
- 用例 8 读 `1.0` ⇒ P1，收工；读 `0.5` ⇒ P2，轴线关闭，下一发转 `bx ≠ by` 的另一族填法；
- 若用例 8 读到 `0.5 < p < 1` ⇒ golden 填了越界批但填法不同（闭窗/后缀/钳末批）⇒ **占位已对上、只差窗口**，
  下一发在这条分支里换窗口（每发一个候选）。

## §6 本地为什么看不见这一行（诚实标注）

`tools/radius_hostsim.py` 只有 `--seg` 才把 `a.seg` 置真，而本地 519 条用例 **`bx == by` 519/519**
⇒ `b >= bx` **不可达** ⇒ 本地门禁 S4/S6 与 v314 必然同数（`64/519` / `wrap-attr-global-scan`）。
这条"相同"不是"没生效"，而是"本地没有 `by > bx` 的输入"—— 与 `AGENTS.md` §8.5 那条纪律一致。
唯一可见的证据是真机这一发。

## §7 门禁（发射前填）

| 项 | 结果 |
|---|---|
| S1 pack_gate | 待填 |
| S2 文件与字节 | 待填 |
| S3 相对基线变化 | 待填 |
| S4 本地偏差 | 待填（期望 `64/519`） |
| S5 NOTES 声明 | 待填 |
| S6 实现语义 | 待填（期望 `wrap-attr-global-scan`） |

## §8 台账（第 127 炮，发射后回填）

| 项 | 值 |
|---|---|
| 时间 | 待填 |
| sid | 待填 |
| 用例 1 | 待填（必须 Pass） |
| 用例 2–7 | 待填（必须全 1.0） |
| 用例 8 | 待填（→ §4 的哪一支） |
"""
wr(os.path.join(DST, 'NOTES.md'), NOTES)
print('NOTES.md 写入完成')
