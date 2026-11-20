# -*- coding: utf-8 -*-
"""造 v264-hahb：v261 原包只把标记窗从 [3m/10, 2m/5) 改成 [3m/8, 2m/5)。

理由：H-A 与 H-B 唯一"活/死判断相反"的区段就是 [0.375E, 0.40E)：
  H-A（信第 37 炮 v261）⇒ 该段全活 ⇒ 读 0.0125
  H-B（信第 36 炮 v260）⇒ 该段全死 ⇒ 读 0
两个预测都是精确格点，且互斥。
"""
import io
import os
import shutil

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v261-bandedge')
DST = os.path.join(ROOT, 'ops', 'radius', 'v264-hahb')


def rd(p):
    return io.open(p, encoding='utf-8', newline='').read()


def wr(p, s):
    bad = [c for c in s if ord(c) < 0x20 and c not in '\n\t']
    assert not bad, '控制字符: %r' % bad[:8]
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)


def main():
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)

    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    src = rd(kp)

    # 1) 调用点：窗口左端 3m/10 -> 3m/8
    o1v = '(a.m * 3) / 10, (a.m * 2) / 5,'
    n1v = '(a.m * 3) / 8, (a.m * 2) / 5,'
    assert src.count(o1v) == 1, '调用点不唯一'
    src = src.replace(o1v, n1v, 1)
    c1 = '// [v261] 标记区 = [3m/10, 2m/5)'
    c2 = '// [v264] 标记区 = [3m/8, 2m/5)'
    assert src.count(c1) == 1, '尾部注释不唯一'
    src = src.replace(c1, c2, 1)

    # 2) 注释块
    old2 = """            // [v261] 窄窗口直测死区左端：标记区 = [imark, imark_hi) = [3m/10, 2m/5) = [0.30m, 0.40m)
            //   宽度 0.10m = 10% 的查询 = 16 槽（E=160 口径，仅用于数槽；比值与 E 无关）。
            //   窗口**跨过**假说左端 0.35m ⇒ 读数把左端按 4 槽一档钉住：
            //     left = 0.30/0.325/0.35/0.375/0.40 ⇒ 0 / 0.0125 / 0.025 / 0.0375 / 0.05
            //   本炮预登记：0.025（= 8/320，窗口内 [0.30m,0.35m) 全活、[0.35m,0.40m) 全死）。
            //   ⚠️ 窗口边界与槽格严格对齐：48/160 == 3/10、64/160 == 2/5，与 m 是否整除无关。"""
    new2 = """            // [v264] H-A / H-B 的分歧段直测：标记区 = [imark, imark_hi) = [3m/8, 2m/5)
            //   这是两条自洽解里**唯一活/死判断相反**的区段：
            //     H-A（信第 37 炮 v261）：[0.375, 0.40) 全活 ⇒ 读 0.0125（= 4/320）
            //     H-B（信第 36 炮 v260）：[0.375, 0.40) 全死 ⇒ 读 0
            //   宽度 0.025m = 2.5% 的查询 = 4 槽（E=160 口径，仅用于数槽；比值与 E 无关）。
            //   ⚠️ 4 槽恰好等于已知的结构量漂移上限（36/37 炮互差 0.025E）⇒ 本炮的判决力依赖
            //      "结构量零漂移"，这一点由 v262-q2rep 单独测。"""
    assert old2 in src, '注释块没找到'
    src = src.replace(old2, new2, 1)

    # 3) 头注释里的包名
    src = src.replace('// [v261] 窄窗口：把标记区收成 [3m/10, 2m/5)',
                      '// [v264] 直测 H-A/H-B 分歧段：标记区 [3m/8, 2m/5)', 1)
    wr(kp, src)

    notes = u"""# v264-hahb —— 04 Radius：只标记 [3m/8, 2m/5)，直接分开 H-A 与 H-B

> 与 `v261-bandedge` 的**唯一变量** = 标记窗左端 `3m/10` → `3m/8`（1 个整数表达式）。
> kernel 其余逐字节相同，host / tiling / tiling_key 完全相同。**探针包，不填真实邻居**。

## §1 为什么只打这一段

两条自洽解（见 `AGENTS.md` 顶部绿块 §三、`build/anchor/ANCHOR_REPORT.md` §17）：

| 假说 | 死槽集 | `[0.375E, 0.40E)` | `[0.40E, 0.50E)` |
|---|---|---|---|
| **H-A**（信第 37 炮 `v261`） | `[0.25,0.30)` 8 + `[0.40,0.50)` 16 | **全活** | 全死 |
| **H-B**（信第 36 炮 `v260`） | `[0.25,0.30)` 4 + `[0.375,0.50)` 20 | **全死** | 全死 |

⇒ 两案在 `[0.25,0.30)` 与 `[0.40,0.50)` 上只是"数量差 4"，而在 **`[0.375,0.40)` 上活/死相反**。
⇒ 所以把整条尺子收成这一段，是 1 发能拿到的最大判决力。

## §2 预期

标记窗 = 0.025m 的查询 = 4 槽（E=160 口径；**比值与 E 无关**，因为窗宽恒为 0.025E）。

| 读数 | 含义 |
|---|---|
| **`0`** | 这一段全死 ⇒ **H-B 成立**（第 36 炮可信、第 37 炮多计 4 槽）⇒ 死槽集 = `[0.25,0.30)` 的一半 + `[0.375,0.50)` |
| **`0.0125`**（= 4/320） | 这一段全活 ⇒ **H-A 成立**（第 37 炮可信、第 36 炮多计 1 个查询）⇒ 死槽集 = `[0.25,0.30)` 全 8 + `[0.40,0.50)` |
| 其它 | 两案皆否，死区几何要重来 |
| `0.025` | 窗口被算宽了一倍（`m` 与槽格不齐）⇒ 先查量化，不要当读数 |

⚠️ **前提**：`-2 ∉ [-1, n−1]`（P2）、窗外写 `-3`（同样不在值域）、`row0` 按查询成块。
⚠️ **判决力的软肋**：`0.0125` 与 `0` 只差 4 槽，而 36/37 炮互差正是 `0.025E = 4 槽`
⇒ 本炮的可信度完全押在"结构量（覆盖率类读数）与数据抽签无关、且跨炮零漂移"上。
这条前提由 `v262-q2rep`（`v260` 逐字节复现）单独测；**若 `v262` 读数偏离 `0.175`，本炮读数也不可用**。

## §3 读法（预登记，发射前不许改）

1. 先看用例 1 是否 **Pass**：`bx₁ = by₁ = 1` ⇒ `px[0] = 0`，探针与语义无关，应 Pass。
2. 用例 2 的 `precision` 按 §2 表落档；同时记 µs。
3. 用例 3–8 必为 `Skipped`（判题遇首个失败即停）。

## §4 门禁

```
python tools/pre_submit.py ops/radius/v264-hahb --base ops/radius/v261-bandedge
```

## §5 成绩（发射后填）

| 项 | 值 |
|---|---|
| 提交 ID (sid) | 待填 |
| 用例 1 | 待填（期望 Pass + µs） |
| 用例 2 | 待填（期望 `0` 或 `0.0125` + µs） |
| 用例 3–8 | 待填（期望 Skipped） |
| 判决 | 待填：`0` ⇒ H-B；`0.0125` ⇒ H-A；其它 ⇒ 两案皆否 |

## §6 成本

* 额度：1 发。
* 时间：`kcap = 0` ⇒ 一次距离都不算，纯标量写 ⇒ 与 `v255`–`v261` 同量级（10–16 µs）。
* 风险：探针包对真实语义贡献为 0；它只买"死区几何"这一个信息。
"""
    wr(os.path.join(DST, 'NOTES.md'), notes)

    rdme = u"""# v264-hahb

`v261-bandedge` 原包，只把标记窗左端从 `3m/10` 改成 `3m/8`
⇒ 标记区 `[3m/8, 2m/5)` = H-A / H-B 唯一活死相反的那一段。

* 预期：`0` ⇒ H-B；`0.0125` ⇒ H-A。
* 门禁：`python tools/pre_submit.py ops/radius/v264-hahb --base ops/radius/v261-bandedge`
* 详见 `NOTES.md`。
"""
    wr(os.path.join(DST, 'README.md'), rdme)

    # CRLF 体检
    for rel in ('op_kernel/radius.cpp', 'NOTES.md', 'README.md'):
        b = open(os.path.join(DST, *rel.split('/')), 'rb').read()
        assert b'\r\n' not in b, 'CRLF: ' + rel
    print('OK 已生成', DST)
    print('kernel 差异行数：', sum(1 for a, b in zip(rd(os.path.join(SRC, 'op_kernel', 'radius.cpp')).split('\n'),
                                              rd(kp).split('\n')) if a != b))


if __name__ == '__main__':
    main()
