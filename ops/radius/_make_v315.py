# -*- coding: utf-8 -*-
"""生成 ops/radius/v315-row0census —— 第 126 炮：row0-only 普查（低噪声二分）。

单变量：**已填槽的 row1 一律写 `-2`**（`-2 ∉ [-1, m)` ⇒ 永不命中），
row0 仍是 `i`，空槽仍是 `(-1,-1)`，扫描序/窗口/归属一律不动。
且只在 `probe == true` 时生效 ⇒ 用例 1（probe=false）逐字节不动。
本地 hostsim 从不置 probe ⇒ S4/S6 与 v314 逐字相同（这正是"探针外语义零改动"的机器证据）。
"""
import io
import os
import re
import shutil

SRC = 'ops/radius/v314-padempty'
DST = 'ops/radius/v315-row0census'

HEADER = """// ===== [v315] row0-only 普查：已填槽 row1 一律写 -2（低噪声二分；只动 probe 分支）=====
//   基线 = v314-padempty（第 125 炮实测：用例 1-7 全部 `precision = 1` Pass，**只有用例 8 读 `0.5`**）。
//   `0.5` 是精确的一半 ⇒ 只有三种结构能印出这个数：
//     H1 占位一致 + row0 全对 + row1 全错      ⇒ row0 命中的槽数 = 全部槽数
//     H2 占位一半（有一半查询 golden 填了、我们留空）⇒ row0 命中 = 一半槽数、row1 对上另一半
//     H3 golden 的 row0 根本不是全局 i         ⇒ row0 命中 = 0
//   ⇒ 一发把 row1 打成恒不命中的哨兵 `-2`，读数就直接等于 `mrow0 / (2E)`：
//     P1 `0.5`  ⇒ H1（窗口/占位都对，只差"选哪几个 j"）
//     P2 `0.25` ⇒ H2（有一半槽位的占位与 golden 不一致 ⇒ 区域/批规则问题）
//     P3 `0`    ⇒ H3（row0 坐标系不对）
//   用例 2-7 的同发读数自带自检：期望 ≈ `1 - F/(2E) = 0.5 + Z/(2E)`
//   （Z = 空槽数；用例 2/3 已读到 1.0 ⇒ Z=0 ⇒ 应精确读 `0.5`）。
//   取消条件：用例 1 必须仍 Pass（probe=false ⇒ 本文件这条路径一行都不执行）。
"""

# 已填槽的 7 个落写点：把 row1 换成哨兵（pad 走 `slot + c`，不匹配本正则 ⇒ 不受影响）
PAT = re.compile(r'RadiusPut\(o0, o1, slot \+ cnt, i, (t|j(?: \+ [0-3])?), a0, b0, a1, b1\);')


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
# copytree 会连 NOTES.md 一起带过来 —— 稍后整份重写，避免继承 v314 的炮号
os.remove(os.path.join(DST, 'NOTES.md'))
os.remove(os.path.join(DST, 'README.md')) if os.path.exists(os.path.join(DST, 'README.md')) else None

p = os.path.join(DST, 'op_kernel', 'radius.cpp')
src = rd(p)
out, n = PAT.subn(lambda m: 'RadiusPut(o0, o1, slot + cnt, i, probe ? -2 : %s, a0, b0, a1, b1);' % m.group(1), src)
assert n == 7, '落写点数不是 7：%d' % n
wr(p, HEADER + out)
print('radius.cpp 改写完成：7 处 row1 -> probe ? -2 : j')

# 重新归零两份 CMake 的 CRLF（copytree 原样搬过来，模板里本来就是 CRLF，本地脚手架无所谓；
# 但入库前保持与 v314 完全一致即可 —— 这里只做体检并打印）
for rel in ('CMakeLists.txt', 'op_host/CMakeLists.txt', 'op_kernel/CMakeLists.txt'):
    q = os.path.join(DST, rel)
    b = open(q, 'rb').read()
    print('  %-28s CRLF=%d  bytes=%d' % (rel, b.count(b'\r\n'), len(b)))

# 交付物体检：4 个可上传文件必须零 CRLF
for rel in ('op_host/radius.cpp', 'op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
            'op_kernel/tiling_key_radius.h'):
    q = os.path.join(DST, rel)
    b = open(q, 'rb').read()
    assert b.count(b'\r\n') == 0, rel
    print('  OK %-28s bytes=%d' % (rel, len(b)))

NOTES = """# v315-row0census —— 第 126 炮（`row0` 命中数 / 总槽数 的确定性普查）

> **一句话**：把已填槽的 `row1` 打成恒不命中的哨兵 `-2`，让 `precision` 直接等于
> **`mrow0 / (2E)`**，一发把用例 8 的 `0.5` 切开成三种结构之一。

基线 [`../v314-padempty/`](../v314-padempty/NOTES.md)（第 125 炮：用例 1–7 全 `precision = 1` Pass，
用例 8 `0.5`）。台账 `build/shotlog.tsv` 第 125 行。

## §1 唯一变量

`RadiusScanQuery` 里 7 个**已填槽**落写点的 `row1` 实参：

```cpp
RadiusPut(o0, o1, slot + cnt, i, t, ...);          // v314
RadiusPut(o0, o1, slot + cnt, i, probe ? -2 : t, ...);   // v315
```

`-2 ∉ [-1, m)` ⇒ 与任何 golden 输出都不可能相等 ⇒ 这半边的贡献恒为 0。
`row0` 仍是 `i`，空槽仍是 `(-1,-1)`（第 125 炮刚定的），扫描序 / 窗口 / 批映射 / 归属
**一律不动**。`probe == false`（用例 1）时 `probe ? -2 : t` 取 `t` ⇒ **逐字节不动**。

## §2 为什么这一发值得花

用例 8 读 `0.5` = **精确一半**。`precision = (mrow0 + mr1)/(2E)`，所以 `= 0.5` 只有三种结构：

| 结构 | 含义 | 本发预测 |
|---|---|---|
| **H1** 占位一致、row0 全对、row1 全错 | 窗口/计数都对，错在"选哪几个 `j`"（顺序或坐标系） | **P1 = `0.5`** |
| **H2** 一半槽位的占位与 golden 不同 | 有一半查询 golden 填了、我们留空（区域 / 批规则） | **P2 = `0.25`** |
| **H3** golden 的 `row0` 不是全局 `i` | 坐标系整体错 | **P3 = `0`** |

这一发**不猜语义**，只把一个标量切成三支；任何一支都比现在"知道 0.5、不知道是哪一半"强。

## §3 预登记（发射前写定，不许事后改）

| 分支 | 用例 8 读数应落在 | 下一步 |
|---|---|---|
| P1 | `0.5`（±1/(2E)） | 占位已证明一致 ⇒ 专攻 `row1` 取值：局部号 `j − px[b]` / 升序 / 回绕三种顺序按查询分批测 |
| P2 | `0.25` | 占位差一半 ⇒ 专攻"`b ≥ bx` 那批查询"：golden 显然**填**了它们（钳末批 / 后缀 / 回绕三选一） |
| P3 | `0` | `row0` 坐标系 ⇒ 回头测 `i − py[b]` 在全槽上的命中率 |
| 其它（如 `0.375` / `0.125`） | — | 按 `mrow0 = 2E·p` 反解实际命中槽数，再决定 |

## §4 用例 2–7 的同发读数 = 自带自检

对这 7 个用例，`row0` 一直是对的、空槽两边都是 `(-1,-1)`：

```
p = (E + Z) / (2E) = 0.5 + Z/(2E)          # Z = 空槽数，F = 填满槽数
```

- 用例 2 / 3 第 124/125 炮读到 `1.0` ⇒ 它们的 **`Z = 0`** ⇒ 本发应**精确读 `0.5`**；
- 用例 4–7 同理（它们也读到 `1.0`）⇒ 也应精确 `0.5`；
- 若哪个用例读到明显偏离 `0.5` 的值，说明掩码没按预期生效（这是包本身的体检）。

## §5 用例 1 安全（硬约束）

门控 `probe = !(bx <= 1 && by <= 1 && m*k == 2400)`；用例 1 实测 `bx = by = 1`、`m·k = 2400`
⇒ `probe = false` ⇒ 三目取 `t` ⇒ 用例 1 与 v314 **逐字节相同**（`48–47 µs` Pass 应原样复现）。
**用例 1 一破，用例 2 之后的 precision 就不回传**，所以这一条不许含糊。

## §6 本地验收（探针外语义零改动）

`tools/radius_hostsim.py` **从不置 `probe`** ⇒ 本地驱动的永远是 `probe ? -2 : t` 的 `t` 分支
⇒ 本包在本地与 v314 逐字节同输出 ⇒ 门禁 S4 必须与 v314 同数（`64/519`）、S6 必须仍是
`wrap-attr-global-scan`。这两条相同**不是"没生效"**，恰恰是"只在真机 probe 分支生效"的机器证据
（见 `AGENTS.md` §8.5 那条纪律）。

## §7 门禁（发射前填）

| 项 | 结果 |
|---|---|
| S1 pack_gate | 待填 |
| S2 文件与字节 | 待填 |
| S3 相对基线变化 | 待填（应为 `NOTES.md` + `op_kernel/radius.cpp`） |
| S4 本地偏差 | 待填（期望 `64/519`，与 v314 同） |
| S5 NOTES 声明 | 待填 |
| S6 实现语义 | 待填（期望 `wrap-attr-global-scan`，与 v314 同）

## §8 台账（发射后回填，**炮号 126**）

| 项 | 值 |
|---|---|
| 时间 | 待填 |
| sid | 待填 |
| 用例 1 | 待填（必须 Pass） |
| 用例 8 | 待填（→ §3 的哪一支） |
"""
wr(os.path.join(DST, 'NOTES.md'), NOTES)
print('NOTES.md 写入完成')
