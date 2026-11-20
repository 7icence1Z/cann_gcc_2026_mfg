# -*- coding: utf-8 -*-
"""生成 `v359-vsflag`：把稠密扫内层**每查询一次的 `PipeBarrier<PIPE_ALL>()`** 换成真机证过的
`SetFlag<HardEvent::V_S>(0); WaitFlag<HardEvent::V_S>(0);`（逐字抄 `v332-gridtile-fp32` L647–648，
该包第 144 炮真机 8/8 Pass）。

用法：`python -B build/_mk_v359.py [基线包名]`，默认 `v358-gmask`。
若第 153 炮（`v358-gmask`）崩/WA，就用 `v355-mkword-novec` 作基线重跑本脚本。

唯一变量：**同步原语**（全流水线栅栏 → V→S 单事件握手）。载入、d2、掩码、压实/取值、写端一字不动。
"""
import io
import os
import sys
import hashlib

BASE = sys.argv[1] if len(sys.argv) > 1 else 'v358-gmask'
SRC = os.path.join(r'D:\cann_gcc_2026_mfg\ops\radius', BASE)
DST = r'D:\cann_gcc_2026_mfg\ops\radius\v359-vsflag'
assert os.path.isdir(SRC), SRC

os.makedirs(DST, exist_ok=True)
_n = 0
for root, _d, _f in os.walk(SRC):
    for fn in _f:
        s = os.path.join(root, fn)
        rel = os.path.relpath(s, SRC)
        d = os.path.join(DST, rel)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        with io.open(s, 'rb') as fh:
            b = fh.read()
        with io.open(d, 'wb') as fh:
            fh.write(b)
        _n += 1
print('copied %d files from %s' % (_n, BASE))

kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
t = io.open(kp, encoding='utf-8', newline='').read().split('\n')
_n_vs0 = sum(1 for l in t if 'SetFlag<HardEvent::V_S>(0);' in l)
print('base already has %d V_S(0) handshake(s)' % _n_vs0)

# 锚：稠密扫内层「V 写完 → 标量读」的那一处 PIPE_ALL
cand = [i for i, l in enumerate(t) if l.strip().startswith('PipeBarrier<PIPE_ALL>();') and '标量读' in l]
assert len(cand) == 1, cand
i1 = cand[0]
print('anchor line %d: %s' % (i1 + 1, t[i1].strip()))
old = t[i1]
assert '标量读' in old

new = [
    '                // [v359] 每查询一次的**全流水线栅栏**换成 V→S 单事件握手（逐字抄 v332 L647–648，',
    '                //   该包第 144 炮真机 8/8）：PIPE_ALL 会把 MTE 上的预取一起等掉，而这里只需等向量写完。',
    '                SetFlag<HardEvent::V_S>(0);',
    '                WaitFlag<HardEvent::V_S>(0);',
]
t = t[:i1] + new + t[i1 + 1:]

txt = '\n'.join(t)
assert '\r' not in txt
assert not [c for c in txt if ord(c) < 0x20 and c not in '\n\t']
assert 'PRINTF' not in txt and 'getenv' not in txt
assert txt.count('SetFlag<HardEvent::V_S>(0);') == _n_vs0 + 1, 'expect exactly one new V_S handshake'
with io.open(kp, 'w', encoding='utf-8', newline='\n') as f:
    f.write(txt)
md5 = hashlib.md5(txt.encode('utf-8')).hexdigest().upper()
print('kernel %d B  %d lines  md5 %s' % (len(txt.encode('utf-8')), len(t), md5))

NOTES = u"""# v359-vsflag —— 第 154 炮：内层**每查询一次的 `PipeBarrier<PIPE_ALL>()` → `V_S` 单事件握手**

## §1 血统与唯一变量
基线 = `__BASE__`。本发**只改一处同步原语**：稠密扫内层「向量侧写完 → 标量侧读」那道
`PipeBarrier<PIPE_ALL>()` 改成
```cpp
SetFlag<HardEvent::V_S>(0);
WaitFlag<HardEvent::V_S>(0);
```
（逐字抄 [`v332-gridtile-fp32`](../v332-gridtile-fp32/op_kernel/radius.cpp) L647–648 —— 该包第 144 炮真机 **8/8 Pass**，同一位置、同一用途。）
载入、`d2` 算法与累加次序、压实/取值、自剔除、截断、空槽 `(-1,-1)`、门控**一字不动**。

## §2 为什么值得一发
`PIPE_ALL` 是**全流水线栅栏**：它不只等向量单元，还会把 MTE2 上正在跑的**下一块预取**一起等掉，
把「载入/计算重叠」压成串行。而这里真正需要的只是「等向量写完，好让标量读 `sel`」。
这道栅栏是**每查询每块一次**（`nq × 块数` 次），在 `n` 大、块多的格子上是纯开销。

成本量级（用第 152 炮时序反推）：c3 每核约 `M·n/40 ≈ 2e6` 元素、约 215k cycle；
若栅栏每次 ~20–100 cycle，则 `M_core` 次即占 5–25%。
c4/c5 的扫描成本远大于栅栏次数 ⇒ **本轮主要目标是 c3（现在 `t/tbest` 2.91×，第三烂）**，
c4/c5/c6 只期望小幅；c1/c2/c7/c8 不进 `RadiusGridScan` ⇒ 构造性 no-op。

## §3 风险
`HardEvent::V_S` 在本仓 38 个包出现过，其中 `v326-vecgate` / `v327-vecgate3` / `v332-gridtile-fp32`
是**真机跑过 8/8** 的包 ⇒ 这是「真机编过 + 跑过」的形态，不是没证过的 API。
唯一的语义风险：少等了某个流水线导致读到旧 `sel`（= WA）。若出现逐格 WA，说明向量写与标量读之间
还有别的依赖，退回 `PIPE_ALL` 即可。

## §4 预期（发前登记）
- 全 8 格 **Pass**。
- c3 明显下降（10–25%）；c4/c5/c6 小幅下降（0–5%）；c1/c2/c7/c8 留在 46.0 / 14.6 / 62.7 / 17.5 µs 附近。

## §5 读法（判决表）
| 读数 | 判决 | 下一步 |
|---|---|---|
| 8/8 Pass 且 c3 降 ≥10% | 栅栏确实是 c3 的实项 | 把 qblock 层那道 `PIPE_ALL` 也按同样方式收窄 |
| 8/8 Pass 但 c3 不动 | 栅栏不是实项（被重叠吃掉了） | 转攻向量指令条数 / 写端 |
| 任一格 WA | V_S 少等了流水线 | 退回 `PIPE_ALL`，此路封闭 |
| 任一格 507035/RE | 事件 id 冲突 | 换 id（如 3）重发一次，仍崩则封闭 |

## §6 附注
本包与基线的 diff **只有 4 行**（1 行删、3 行加），UB 布局与所有槽地址逐字节相同。
"""
NOTES = NOTES.replace('__BASE__', BASE)
with io.open(os.path.join(DST, 'NOTES.md'), 'w', encoding='utf-8', newline='\n') as f:
    f.write(NOTES)

rp = os.path.join(DST, 'README.md')
r = io.open(rp, encoding='utf-8', newline='').read()
head = (u'# v359-vsflag\n\n> 血统 = `' + BASE + u'`。唯一变量：内层每查询一次的 `PipeBarrier<PIPE_ALL>()` '
        u'→ `SetFlag/WaitFlag<HardEvent::V_S>(0)`（逐字抄 v332 L647–648，真机 8/8）。\n\n')
if not r.startswith('# v359-vsflag'):
    r = head + r
with io.open(rp, 'w', encoding='utf-8', newline='\n') as f:
    f.write(r)
print('NOTES %d B' % len(NOTES.encode('utf-8')))
print('OK 产出:', DST)
