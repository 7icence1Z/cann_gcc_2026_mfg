# -*- coding: utf-8 -*-
"""v940 与 v1460 同口径判定：
   ① 找 v940 的逐格 µs（FACTS 内多处交叉）
   ② 用【今天的 tbest】重算 v940 的衍生均分
   ③ 与 v1460 实测 30.31 比
   score = 100/(1+ln(t/tbest)/ln1.5),  ln1.5 = 0.405465
"""
import io, math

LN15 = 0.405465

def sc(t, tb):
    return 100.0 / (1.0 + math.log(t / tb) / LN15)

# 今天的 tbest（_read_shot.py 当场打印）
TB = [5.130, 4.527, 32.367, 85.356, 67.390, 38.860, 5.197, 4.660]

# v1460 实测
V1460 = [10.937, 7.437, 70.486, 603.234, 265.790, 394.182, 12.670, 8.117]

# v940 候选读数（从 FACTS 捞出来的；c3/c6 待定）
V940 = {
    'c1': 9.30, 'c2': 7.59, 'c7': 9.81, 'c8': 8.31,
    'c4': 584.988, 'c5': 266.638,
    'c3': None, 'c6': None,
}

# 在 FACTS.md 里找 v940 的 c3/c6 读数（形如 "70.xxx" / "39x.xxx" 且同行有 v940）
t = io.open('FACTS.md', encoding='utf-8', newline='').read()
L = t.split('\n')

print('== 找 c3/c6 的 v940 读数 ==')
import re
for i, l in enumerate(L, 1):
    if 'v940' in l:
        for m in re.finditer(r'(\d{2,3}\.\d{2,3})\s*/\s*(\d{3,4}\.\d{2,3})', l):
            a, b = float(m.group(1)), float(m.group(2))
            if 60 <= a <= 90 and 350 <= b <= 520:
                print('%6d  c3=%.3f c6=%.3f   %s' % (i, a, b, l[:150]))

print()
print('== 用今天 tbest 重算 ==')
print('%-6s %10s %10s %10s' % ('格', 'tbest', 'v940 µs', 'v940 分'))
tot_a = 0.0
for k, idx in (('c1',0),('c2',1),('c7',6),('c8',7),('c4',3),('c5',4)):
    t940 = V940[k]
    s = sc(t940, TB[idx])
    tot_a += s
    print('%-6s %10.3f %10.3f %10.2f' % (k, TB[idx], t940, s))

print()
print('== v1460 实得分 ==')
tot_b = 0.0
tot_b2 = 0.0
for i, (t1, tb) in enumerate(zip(V1460, TB)):
    s = sc(t1, tb)
    tot_b += s
    print('c%d     %10.3f %10.3f %10.2f   t/tb=%.3f' % (i+1, tb, t1, s, t1/tb))

print()
print('v1460 实测八格均分 = %.2f' % (tot_b/8))
print('（_read_shot.py 报 30.31 ⇒ 公式自洽校验）')
print()
print('六格（除 c3/c6）对比：v940 小计 %.2f   v1460 小计 %.2f' % (tot_a, tot_b - (sc(V1460[2],TB[2])+sc(V1460[5],TB[5]))))
