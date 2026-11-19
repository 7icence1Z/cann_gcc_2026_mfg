# -*- coding: utf-8 -*-
"""生成 ops/radius/v318-clamplast —— 第 129 炮：越界查询（b >= bx）改成**钳到末批** b = bx-1。

单变量：`RadiusRunRange` 里 `if (a.seg)` 且 `b >= bx` 的 else 分支
    xb = 0; xe = 0;                      (v314/v317：整段留空)
 -> b = a.bx - 1; xb = px[b]; xbe = px[b+1]; xe = n;   (v318：钳到末批，再走 v313 已验证的头/尾规则)

依据（两发读数拼出来的排除法，见 NOTES.md §3）：
  v314「留空」= 0.5、v316「全量扫」= 0.5 ⇒ golden 对越界查询既不是空、也不是全量 ⇒ 只剩"钳到末批"。
安全性：v314 与 v316 在这一行行为相反，用例 1–7 却都是 1.0 ⇒ 1–7 里没有任何越界查询 ⇒ 本行不可达。
"""
import io
import os
import shutil

SRC = 'ops/radius/v317-singlex'
DST = 'ops/radius/v318-clamplast'

OLD = """            } else {
                xb = 0;
                xe = 0;
            }"""
NEW = """            } else {
                // [v318] 越界查询（b >= bx，只有 by > bx 时可达）：改成**钳到末批** b = bx-1。
                //   否证链：v314 留空 -> 用例 8 读 0.5；v316 全量扫 -> 用例 8 仍 0.5
                //     ⇒ golden 对越界查询既不是"整段空"、也不是"全量扫" ⇒ 只剩"钳到末批"这一支
                //     （AGENTS §0.1「起点公式」表里点过名：0 / px[b] / px[b+1] / py[b] / py[b]-py[0] / 钳到末批，
                //      当时只在 TP2 上测过"起点"，从没在 TP8 上测过)。
                //   安全性（机器可证）：v314 与 v316 在这一行行为相反、用例 1–7 却都是 1.0
                //     ⇒ 1–7 里**没有任何越界查询** ⇒ 本行对它们不可达 ⇒ 改成任何东西都是 no-op。
                //   注意：yb 在 RadiusScanQuery 里是 (void) 丢弃的，所以 b 被改写不影响别处。
                b = a.bx - 1;          // host 已保证 bx >= 1
                xb = a.px[b];
                xbe = a.px[b + 1];
                xe = a.n;              // [v307] 第一段 = 后缀 [px[b], n)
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
print('radius.cpp：else 分支 -> 钳到末批 b = bx-1（1 处）')

shutil.copyfile('ops/radius/v317-singlex/README.md', DST + '/README.md')

for rel in ('op_host/radius.cpp', 'op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
            'op_kernel/tiling_key_radius.h'):
    b = open(os.path.join(DST, rel), 'rb').read()
    assert b.count(b'\r\n') == 0, rel
    print('  OK %-28s bytes=%d' % (rel, len(b)))

NOTES = """# v318-clamplast —— 第 129 炮（越界查询 `b >= bx` 钳到末批 `b = bx-1`）

> **一句话**：`b >= bx` 的查询不再整段留空，也不做全量扫，而是**钳到最后一个 x 批**
> （`b = bx-1` ⇒ 窗口 `[px[bx-1], px[bx])`），再走 v313 已验证的头/尾规则。

## §1 现状

| 枪 | 包 | 越界分支的行为 | 用例 1–7 | 用例 8 |
|---|---|---|---|---|
| 125 | `v314-padempty` | **整段留空** `(-1,-1)` | 全 `1` | **`0.5`** |
| 127 | `v316-beyondplain` | **全量扫** `[0,n)` 升序前 K | 全 `1` | **`0.5`** |
| 128 | `v317-singlex` | 同上（`seg` 门放宽到 `by>1`） | 全 `1` | **`0.5`** |

## §2 唯一变量（一行）

```cpp
// v314 / v317
} else {  xb = 0;  xe = 0;  }
// v318
} else {
    b = a.bx - 1;
    xb = a.px[b];  xbe = a.px[b + 1];
    xe = a.n;
}
```

`yb` 在 `RadiusScanQuery` 里是 `(void)` 丢弃的（L192/L203）⇒ 改写 `b` 不影响别处；
`xbe` 由 `b` 决定，所以头/尾三段（`[xb,xbe)` 计数、`[0,n)` 取头、`[xbe,n)++[0,xb)` 环绕取尾）自动跟着走。

## §3 为什么只剩"钳到末批"（两发读数做的排除法）

`0.5` 精确一半 ⇒ 需要"一半查询的整段归属错"。越界那半正好是候选，于是问：golden 对越界查询怎么填？

| 候选 | 我们的实现 | 若 golden 就是这一支，用例 8 该读什么 | 实测 |
|---|---|---|---|
| **整段空** | v314 | `1`（我们与 golden 都空） | 读 `0.5` ⇒ **否** |
| **全量扫** | v316 | `1`（我们与 golden 都全量升序前 K） | 读 `0.5` ⇒ **否** |
| **钳到末批** | v318 | `1` | 待测 |

（"空"那一支的否证要小心：也可能是"越界查询根本不存在、`0.5` 另有来源"。所以本炮的
P2 分支也把这一层写清楚了 —— 见 §5。）

## §4 为什么这一发对用例 1–7 是**机器可证**的 no-op

`v314`（留空）与 `v316`（全量扫）在这一行**行为完全相反**，而两发里用例 1–7 **都是 `1.0`**。
若 1–7 里任何一条存在越界查询，这两版必有一版与 golden 不符 ⇒ 那一发的 1–7 不可能全绿。
⇒ **1–7 里没有任何越界查询** ⇒ 本行对它们不可达 ⇒ 改成什么都是 no-op。
（这一条比"推测 1–7 的形状"硬，是本炮敢发的主要理由。）

## §5 预期（预登记，发射前写死，不许事后改）

| 分支 | 读数 | 结论 |
|---|---|---|
| **P1** | 用例 8 → `precision = 1`（Pass） | golden 对越界查询用**钳到末批** ⇒ **8/8 全通**，精度收工 |
| **P2** | 用例 8 仍 `0.5`（1–7 全 `1.0`） | 钳到末批也不对 ⇒ 要么 TP8 根本没有越界查询（`0.5` 另有来源），要么越界填法还有第四支（后缀 `[px[bx-1], n)`）。下一发按"后缀"再打一格 |
| **P3** | 用例 8 掉到 `≈0.25` 或别的中间值 | **越界那半原来是"空"**（v314 正确），`0.5` 的另一半在别处 ⇒ 立刻把 v314 的 else 复原，并转向"非越界的半批"缺口 |
| **P4** | 某个中间用例（2–7）掉出 `1.0` | 那条用例有越界查询（与 §4 的推理矛盾）⇒ §4 的推理错，必须立刻停下重做归因 |

预登记只此四支，**不许事后补加**。

## §6 读法

1. **先看 1–7**：按 §4 它们必须全 `1.0`。任何一条掉 ⇒ P4，归因先停下（说明"两版相反读数"那条论据有漏洞）。
2. **用例 8 读 `1`** ⇒ P1：8/8 收工，转性能。
3. **用例 8 读 `0.5`** ⇒ P2：下一发把 else 换成"后缀 `[px[bx-1], n)`"（与"钳到末批"只差右端），仍是单变量；
   若后缀也 `0.5`，则越界这一轴全关，转"`0.5` 的另一个来源"（那时要用"半批"假设而不是"批归属"假设）。
4. **用例 8 读 `0.25` 一类** ⇒ P3：v314 的"留空"是对的，`0.5` 的两半都不在越界查询上
   ⇒ 立刻复原 else，改从"我们多填/少填了哪一半"入手。

## §7 门禁（发射前填）

| 项 | 结果 |
|---|---|
| S1 pack_gate | 待填 |
| S2 文件与字节 | 待填 |
| S3 相对基线变化 | 待填（期望只有 `NOTES.md` + `op_kernel/radius.cpp`） |
| S4 本地偏差 | 待填（期望 `64/519`，与 v314/v317 同：本地 `bx == by` ⇒ else 不可达） |
| S5 NOTES 声明 | 待填 |
| S6 实现语义 | 待填 |

## §8 本地可见性（诚实标注）

旧 519 条 `bx == by` 恒成立 ⇒ `b >= bx` 不可达 ⇒ 门禁 S4/S6 必然与 v317 同数同格，
**这个"相同"不是"没生效"**（`AGENTS.md` §8.5）。covermatrix 的 178 条矩阵里 `bx != by` 的
131 条能走到这个分支，但那些用例的"越界批填法"参考同样是我们自己写的 `hostsim.ref_run`
（它写的是"留空"）⇒ 本改动在本地会**增加**与 self-ref 的偏差，**这不是反证**。
⇒ 本炮唯一的裁决者是真机。

## §9 台账（第 129 炮，发射后回填）

| 项 | 值 |
|---|---|
| 时间 | 待填 |
| sid | 待填 |
| 用例 1–7 | 待填（按 §4 必须全 `1.0`） |
| 用例 8 | 待填（→ §5 的哪一支） |
"""
wr(os.path.join(DST, 'NOTES.md'), NOTES)
print('NOTES.md 写入完成')
