# -*- coding: utf-8 -*-
"""给 build/_v228_ab.py 加 A9：**尾批全空**（ptr_x[b] == n == m）——§1.1 第 3 行的唯一实测。

为什么要单独造：`ref._force_empty` 把空批按 floor(k*b/e) 散布在**中段**（bx=5,e=2 ⇒ 批 0 与批 2），
永远造不出"最后一个批从 n 起扫"的形态，而这一格正是 v218 的 pass0 空转 + v228 的 `40 % 40 == 0`
两条路殊途同归的边界。
"""
import io
import os

P = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'build', '_v228_ab.py')
s = io.open(P, 'r', encoding='utf-8').read()

# 1) A_SPEC 加一行
old = "        ('A8_same_k1', dict(seed=108, n=30, m=30, d=2, bx=1, k=1, r=2.0)),\n"
new = old + ("        # A9: 尾批全空 —— x 的 40 个点全在批 0，批 1 空 ⇒ ptr_x[1] = 40 = n = m；\n"
             "        # 查询批仍按 ptr_y = [0, 20, 40] 分成两段 ⇒ i >= 20 的 b = 1。\n"
             "        ('A9_same_tailEmpty', dict(seed=109, n=40, m=40, d=2, bx=2, k=6, r=1.0)),\n")
assert s.count(old) == 1
s = s.replace(old, new)

# 2) 构造 A9 的 CASE（手改 ptr_x，但保持 x == y 逐点相同）
old = """        else:
            c = ref.gen_case(same_points=True, **kw)
        assert c.x.shape[0] == c.y.shape[0]
        assert np.array_equal(c.x, c.y) and np.array_equal(c.ptr_x, c.ptr_y)
        cases[tag] = c
"""
new = """        elif tag == 'A9_same_tailEmpty':
            # 尾批全空：ptr_x = [0, 40, 40]（批 1 没有 x 点、起点正好 = n = m），
            # ptr_y = [0, 20, 40]（查询仍分两批，i >= 20 落在 b = 1）。
            # x == y 逐点相同（不可见性的前提），只是**批划分不同** —— 这一格就是
            # §1.1 第 3 行：v218 扫 [n,n)+[0,n)，v228 扫 [0, m)（40 % 40 == 0）。
            c0 = ref.gen_case(seed=109, n=40, m=40, d=2, bx=2, k=6, r=1.0)
            c = ref.CASE(x=c0.x, y=c0.x.copy(), r=c0.r, k=c0.k,
                         ptr_x=np.array([0, 40, 40], dtype=np.int64),
                         ptr_y=np.array([0, 20, 40], dtype=np.int64),
                         ignore_same=False, dtype='f32')
        else:
            c = ref.gen_case(same_points=True, **kw)
        assert c.x.shape[0] == c.y.shape[0]
        assert np.array_equal(c.x, c.y), tag
        if tag != 'A9_same_tailEmpty':
            assert np.array_equal(c.ptr_x, c.ptr_y), tag
        cases[tag] = c
"""
assert s.count(old) == 1
s = s.replace(old, new)
assert '\r' not in s
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('patched _v228_ab.py (A9)')
