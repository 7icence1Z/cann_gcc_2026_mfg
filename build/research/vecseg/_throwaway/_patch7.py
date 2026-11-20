# -*- coding: utf-8 -*-
"""bugfix：seg == false（bx==1 且 by==1）时出厂令 xb=0、xe=n、**xbe=0**
   ⇒ 门内 pass0 = [0,0) 空、pass1 = [0,n)，不存在"再测一遍"。
   windows() 原来无条件返回 (px[b], px[b+1]) = (0,n)，把单批也当成"窗=全数组"，
   于是 B 被算成全部命中 ⇒ 期望里凭空多出一份重复。"""
import io

p = 'build/research/vecseg/xcheck.py'
s = io.open(p, encoding='utf-8', newline='').read()

old = """    px = [int(v) for v in np.asarray(c.ptr_x).reshape(-1)]
    py = [int(v) for v in np.asarray(c.ptr_y).reshape(-1)]
    m = int(c.y.shape[0])
    out = []
    b = 0
    for i in range(m):
        while b + 1 < len(py) - 1 and py[b + 1] <= i:
            b += 1
        be = min(b, bx - 1)
        out.append((px[be], px[be + 1]))
    return out"""
new = """    px = [int(v) for v in np.asarray(c.ptr_x).reshape(-1)]
    py = [int(v) for v in np.asarray(c.ptr_y).reshape(-1)]
    m = int(c.y.shape[0])
    if bx == 1 and by == 1:
        # 出厂：seg = (bx>1)||(by>1) = false ⇒ xb=0, xe=n, **xbe=0**（门内第一段为空）
        return [(0, 0)] * m
    out = []
    b = 0
    for i in range(m):
        while b + 1 < len(py) - 1 and py[b + 1] <= i:
            b += 1
        be = min(b, bx - 1)
        out.append((px[be], px[be + 1]))
    return out"""
assert old in s
s = s.replace(old, new)
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('patched windows()')
