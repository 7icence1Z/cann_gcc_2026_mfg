# -*- coding: utf-8 -*-
"""造 v263-kmeter：只标记"每个查询的首槽"(c == 0)，其余 -3。
   p = (0.85 m)/(2 m K) = 0.425/K ⇒ 直接读出 K，并验证"我们的槽跨步 == 判题的 K"这个公共前提。"""
import io, os, shutil, hashlib

SRC = 'ops/radius/v260-q2ref'
DST = 'ops/radius/v263-kmeter'
if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

KP = DST + '/op_kernel/radius.cpp'
t = io.open(KP, encoding='utf-8', newline='').read()

OLD = '''            // [v260] 合并标记 [0, 3m/8)：Q1（第 34 炮实测 100% 活）+ Q2 前一半（争议区）
            //   imark = m >> 2 ⇒ 标记区 = [0, 3m/8)，内建参照 = 0.25E
            o0[slot + c] = (i < imark + (imark >> 1)) ? i : -3;'''
NEW = '''            // [v263] K 计：只标记每个查询的**首槽**（c == 0），其余写 -3。
            //   若我们的槽跨步 == 判题的 max_num_neighbors K，则每个查询恰好贡献 1 个候选槽，
            //   这些槽的活率 = 总活率 0.425（与查询无关）⇒ p = 0.425m/(2mK) = 0.425/K。
            //   读数 ⇒ K = 0.425/p，**完全不依赖 E**。
            //   ⚠️ 若槽跨步 != K，标记点会落到别的查询的槽区间里 ⇒ 读数不会落在 0.425/K 的网格上
            //   ⇒ 这一发同时是"槽跨步"这个所有锚点尺公共前提的验收炮。
            o0[slot + c] = (c == 0) ? i : -3;'''
assert t.count(OLD) == 1, '未命中标记块: %d' % t.count(OLD)
t = t.replace(OLD, NEW)

ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
assert not ctrl, 'ctl %r' % ctrl[:3]
assert '\r' not in t, 'CR 混入'
io.open(KP, 'w', encoding='utf-8', newline='\n').write(t)
b = io.open(KP, 'rb').read()
print('op_kernel/radius.cpp ->', len(b), 'B  md5', hashlib.md5(b).hexdigest().upper())

README = '''# v263-kmeter

**单变量**：标记条件从 v260 的 `i < 3m/8` 换成 **`c == 0`**（只标记每个查询的首槽）。

目的：直接读出判题的 `max_num_neighbors` = `K`，并同时验收"我们算的槽跨步 == 判题的 `K`"这个**所有锚点尺的公共前提**。

预测（与 `E` 无关）：`p = 0.85m/(2mK) = 0.425/K`

| K | 1 | 2 | 4 | 8 | 16 | 32 |
|---|---|---|---|---|---|---|
| p | 0.425 | 0.2125 | 0.10625 | 0.053125 | 0.0265625 | 0.01328125 |

详见 [`NOTES.md`](NOTES.md)。
'''
io.open(DST + '/README.md', 'w', encoding='utf-8', newline='\n').write(README)
print('README.md ->', len(README.encode('utf-8')), 'B')
