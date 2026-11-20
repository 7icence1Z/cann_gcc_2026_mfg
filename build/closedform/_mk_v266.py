# -*- coding: utf-8 -*-
"""造 v266-band375：v264 原包只把窗右端 2m/5 改成 m/2 ⇒ 标记区 [3m/8, m/2) = [0.375E, 0.50E)。

这是"宽窗"判据（m=20 时整 3 个查询 = 24 槽），且 H-B 的预测是**恰好 0**（极端读数）：
  H-B（信 v260/v262 的 0.175，两次逐位复现）⇒ 该区间 20 槽全死 ⇒ 读 0
  H-A（信 v261）⇒ [0.375,0.40) 活、[0.40,0.50) 死 ⇒ 活 4 槽 ⇒ 读 0.0125
  无死区 ⇒ 24 槽全活 ⇒ 读 0.075
"""
import io
import os
import shutil

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v264-hahb')
DST = os.path.join(ROOT, 'ops', 'radius', 'v266-band375')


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

    a = '(a.m * 3) / 8, (a.m * 2) / 5,'
    b = '(a.m * 3) / 8, a.m / 2,'
    assert s.count(a) == 1, '调用点不唯一'
    s = s.replace(a, b, 1)

    s = s.replace('// [v264] 标记区 = [3m/8, 2m/5)', '// [v266] 标记区 = [3m/8, m/2)', 1)

    old_c = """            // [v264] H-A / H-B 的分歧段直测：标记区 = [imark, imark_hi) = [3m/8, 2m/5)
            //   这是两条自洽解里**唯一活/死判断相反**的区段：
            //     H-A（信第 37 炮 v261）：[0.375, 0.40) 全活 ⇒ 读 0.0125（= 4/320）
            //     H-B（信第 36 炮 v260）：[0.375, 0.40) 全死 ⇒ 读 0
            //   宽度 0.025m = 2.5% 的查询 = 4 槽（E=160 口径，仅用于数槽；比值与 E 无关）。
            //   ⚠️ 4 槽恰好等于已知的结构量漂移上限（36/37 炮互差 0.025E）⇒ 本炮的判决力依赖
            //      "结构量零漂移"，这一点由 v262-q2rep 单独测。"""
    new_c = """            // [v266] 宽窗直测 H-B 的"连续死带 [0.375E, 0.50E)"：标记区 = [3m/8, m/2)。
            //   m=20 时 = 查询 7,8,9（24 槽），窗宽 0.125E，量化误差最多 1 个查询。
            //     H-B（信 v260/v262，两次逐位复现 0.175）：该带 20 槽全死 ⇒ 读 **0**
            //     H-A（信 v261）：[0.375,0.40) 活 4 + [0.40,0.50) 死 16 ⇒ 读 0.0125
            //     无死区 ⇒ 24 槽全活 ⇒ 读 0.075
            //   ⇒ 读 0 是**饱和极端值**（教科书式可用读数），不再是 4 槽对 4 槽的模糊比较。"""
    assert old_c in s, '注释块没找到'
    s = s.replace(old_c, new_c, 1)
    wr(kp, s)

    notes = u"""# v266-band375 —— 04 Radius：宽窗直测"连续死带 `[0.375E, 0.50E)`"

> 与 `v264-hahb` 的**唯一变量** = 窗右端 `2m/5` → `m/2`（1 个整数表达式）。
> 标记区 `[3m/8, m/2)` = `[0.375E, 0.50E)`，`m = 20` 时是**整 3 个查询 = 24 槽**（窗宽 `0.125E`，量化误差 ≤ 1 个查询）。

## §1 为什么换宽窗

`v264` 的窗只有 4 槽，`0` 与 `0.0125` 只差 4 槽，正好等于已知的结构量漂移（36/37 炮互差 `0.025E`）⇒ 判不动。
本炮把窗放宽到 24 槽，让 **H-B 的预测变成饱和的 `0`** ——按纪律，极端/饱和读数才是可用读数。

## §2 预期（预登记）

| 读数 | 含义 |
|---|---|
| **`0`** | ✅ **H-B 成立**：`[0.375E, 0.50E)` 整段（20 槽）全死 ⇒ 死区 = 一条连续带，右端正好卡 `E/2` ⇒ 后续直接测带的左端点与"是否按批对齐" |
| `0.0125` | H-A 成立：`[0.375,0.40)` 活、`[0.40,0.50)` 死 |
| `0.075` | 该段无死槽 ⇒ 两条带假说全错，死槽散在别处 |
| 其它 | 量化与预期不符（`m ≠ 20`）⇒ 先用 `p·2E` 的整数性反推 |

## §3 读数前提

* `row1 ≡ -2` ⇒ 每槽最多贡献 1 个匹配元素，`p = 活槽数/(2E)`，与 `E` 无关（比值口径）。
* `m₂ = 20` 由第 39 炮 `v262`（`p = floor(3m/8)/(2m) = 0.175` ⇒ `0.35m ∈ ℤ` 且 `floor(7.5t)=7t` ⇒ `t=1`）给出，**若该窗全活**。
* 窗外写 `-3`（不在 `[-1, n−1]` 值域）⇒ 不贡献。

## §4 门禁

```
python tools/pre_submit.py ops/radius/v266-band375 --base ops/radius/v264-hahb
```

## §5 成绩（发射后填）

| 项 | 值 |
|---|---|
| 提交 ID (sid) | 待填 |
| 用例 1 | 待填 |
| 用例 2 | 待填（期望 `0` / `0.0125` / `0.075`） |
| 用例 3–8 | 待填 |
| 判决 | 待填 |
"""
    wr(os.path.join(DST, 'NOTES.md'), notes)
    wr(os.path.join(DST, 'README.md'), u"""# v266-band375

`v264-hahb` 原包，只把窗右端 `2m/5` 改成 `m/2` ⇒ 标记区 `[3m/8, m/2)` = `[0.375E, 0.50E)`（24 槽，宽窗）。

* 预期：**`0`** ⇒ H-B（连续死带）成立；`0.0125` ⇒ H-A；`0.075` ⇒ 两条带假说全错。
* 门禁：`python tools/pre_submit.py ops/radius/v266-band375 --base ops/radius/v264-hahb`
* 详见 `NOTES.md`。
""")
    for rel in ('op_kernel/radius.cpp', 'NOTES.md', 'README.md'):
        b = open(os.path.join(DST, *rel.split('/')), 'rb').read()
        assert b'\r\n' not in b, 'CRLF: ' + rel
    print('OK 已生成', DST)


if __name__ == '__main__':
    main()
