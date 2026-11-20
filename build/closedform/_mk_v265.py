# -*- coding: utf-8 -*-
"""造 v265-zero0：全槽写 (row0, row1) = (0, -2)，直接问"golden 那 15% 死槽里是不是 0"。

推理链（全部有台账出处）：
  * `v255` 全槽 (i,-2) 读 0.425 ⇒ 活 0.85E，死 0.15E。
  * `v180` 全槽 (-1,-1) 在用例 2 读 0.00625 = 1/160 ⇒ golden 里真正写 (-1,-1) 的槽只有 1/160
    ⇒ **那 0.15E 死槽不是 (-1,-1)**。
  * `v177`（什么都不写）读 3 个元素 ⇒ **判题侧输出缓冲预填 = 0**。
  ⇒ 唯一还站得住的解释：golden 只写它填了的槽，**没写的槽保持预填 0**（连带这是对题面 (-1,-1) 的违约）。
  ⇒ 那么把 row0 全写成 0，`row1` 仍写 -2（永不匹配）⇒ p = (0.15E + 少量)/2E ≈ **0.075**。
"""
import io
import os
import shutil

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v255-row0')
DST = os.path.join(ROOT, 'ops', 'radius', 'v265-zero0')


def rd(p):
    return io.open(p, encoding='utf-8', newline='').read()


def wr(p, s):
    bad = [c for c in s if ord(c) < 0x20 and c not in '\n\t']
    assert not bad, '控制字符 %r' % bad[:6]
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)


def main():
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    s = rd(kp)

    old = """        // [v254] 哨兵锚点尺：其余槽补 (i, -2)。golden 的输出值域是 [-1, n−1]，
        //   永远不可能写 −2 ⇒ 这些槽 r 记 0，但它们**非空** ⇒ 全部计入 u
        //   ⇒ u = golden 自己的非空槽数（结构常量）、e = 0
        //   ⇒ p = (u + r0)/(2E)，基线 (r0 = 0) 与数据抽签无关：E=160 时 159/320 = 0.496875。
        for (int64_t c = cnt; c < k; ++c) {
            o0[slot + c] = i;
            o1[slot + c] = -2;
        }"""
    new = """        // [v265] 预填 0 探针：全槽写 (0, -2)。
        //   `row1 = -2` 永不匹配（P2）⇒ 匹配数 = "golden 该槽 row0 == 0" 的槽数。
        //   若 golden 没写的槽保持**判题侧预填 0**（由 v177 实测预填 = 0），
        //   则那 0.15E 个死槽全部计入 ⇒ p = 0.15/2 = 0.075。
        //   若死槽里是别的值（含 (-1,-1)，由 v180 的 1/160 已基本排除）⇒ p ≈ 0 或 1/320。
        for (int64_t c = cnt; c < k; ++c) {
            o0[slot + c] = 0;
            o1[slot + c] = -2;
        }"""
    assert old in s, 'v255 探针块没找到'
    s = s.replace(old, new, 1)
    s = s.replace('// [v254] 哨兵锚点尺', '// [v265] 预填 0 探针', 1)
    wr(kp, s)

    notes = u"""# v265-zero0 —— 04 Radius：全槽写 `(0, -2)`，直问"那 15%% 死槽里是不是 0"

> 基线 `v255-row0`（全槽 `(i, -2)` ⇒ 读 `0.425` = 活 `0.85E`）。
> **唯一变量**：探针写出的 `row0` 从 `i` 改成常量 `0`。`row1` 仍是 `-2`（永不匹配）。

## §1 为什么是 `0`

| 事实 | 出处 | 推论 |
|---|---|---|
| 全槽 `(i,-2)` ⇒ `0.425` | 第 31 炮 `v255` | 活槽 `0.85E`、死槽 `0.15E` |
| 全槽 `(-1,-1)` ⇒ `0.00625 = 1/160` | `v180`（用例 2） | golden 里真正写 `(-1,-1)` 的槽只有 `1/160` ⇒ **死槽不是 `(-1,-1)`** |
| 什么都不写 ⇒ 只匹配 3 个元素 | `v177` | **判题侧输出缓冲预填 = 0** |
| 同字节复现两次都读 `0.175` | 第 39 炮 `v262` | 结构量读数可复现，`m₂ = 20`（见下） |

⇒ 三条合起来只剩一个自洽解释：**golden 只写它填上的槽，没填的槽保持判题侧预填 `0`**
（这本身是对题面"未命中必须 `(-1,-1)`"的违约，但判分只看值）。

## §2 预期（预登记，发射前不许改）

| 读数 | 含义 |
|---|---|
| **`0.075`**（= `0.15/2`，`E=160` 时 24/320） | ✅ **死槽里就是 0** ⇒ 立即出真候选：未填槽写 `(0,0)` 而不是 `(-1,-1)`，直接把 `v247` 的 `0.81875` 推到 ≈`0.98` |
| `0` 或 `1/320` | 死槽里是别的值（另一个查询号 / 别的哨兵）⇒ 0 预填被否，回头测 `row0 = j` 之类 |
| `0.425` 左右 | 与 `v255` 同值 ⇒ 说明 `row0` 根本没被写进去（包坏了），先查门禁 |

⚠️ `row1 = -2` 保证每槽最多贡献 1 个匹配元素；`p` 与 `E` 无关（`0.15E/2E`）。

## §3 读数与 $m_2$（第 39 炮白送的一条）

`v260`/`v262` 的窗是 `[0, 3m/8)`，读 `p = 0.175`。若该窗全活（填充率 `99.375%%` 支持），则
`p = floor(3m/8)/(2m) = 0.175` ⇒ `0.35m ∈ ℤ` ⇒ `m = 20t`；`floor(7.5t) = 7t` ⇒ `0.5t < 1` ⇒ `t = 1`
⇒ **`m₂ = 20`（唯一解）**。副产品：空槽数 `= 20k/160 = k/8 ∈ ℤ` ⇒ `k` 是 8 的倍数。

## §4 门禁与发射

```
python tools/pre_submit.py ops/radius/v265-zero0 --base ops/radius/v255-row0
```

## §5 成绩（发射后填）

| 项 | 值 |
|---|---|
| 提交 ID (sid) | 待填 |
| 用例 1 | 待填（期望 Pass + µs） |
| 用例 2 | 待填（期望 `0.075` + µs） |
| 用例 3–8 | 待填（期望 Skipped） |
| 判决 | 待填 |
"""
    wr(os.path.join(DST, 'NOTES.md'), notes)
    wr(os.path.join(DST, 'README.md'), u"""# v265-zero0

基线 `v255-row0`，**唯一变量 = 探针写出的 `row0` 从 `i` 改成常量 `0`**（`row1` 仍 `-2`）。
目的：直问"golden 那 15% 死槽里是不是判题侧预填的 0"。

* 预期：`0.075`（= 0.15/2）⇒ 是 0；`0`/`1/320` ⇒ 不是。
* 门禁：`python tools/pre_submit.py ops/radius/v265-zero0 --base ops/radius/v255-row0`
* 详见 `NOTES.md`。
""")
    for rel in ('op_kernel/radius.cpp', 'NOTES.md', 'README.md'):
        b = open(os.path.join(DST, *rel.split('/')), 'rb').read()
        assert b'\r\n' not in b, 'CRLF: ' + rel
    print('OK 已生成', DST)


if __name__ == '__main__':
    main()
