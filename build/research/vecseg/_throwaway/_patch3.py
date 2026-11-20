# -*- coding: utf-8 -*-
"""重写 xcheck.py 的 R 列 oracle 段（旧段的 nextwrap 格口径不对，已由 _diag_ref.py 证伪）"""
import io

p = 'build/research/vecseg/xcheck.py'
s = io.open(p, encoding='utf-8', newline='').read()

# ---- 1) 换掉两个拼接函数 ----
i0 = s.index('def splice_bhead(')
i1 = s.index('def main():')
new_funcs = '''def splice_bhead(B, asc, k):
    """出厂写序（bhead=1）的可证等价式：L = B_list ++ 升序表[0 : k-|B|]（DESIGN §c 引理 2）"""
    res = []
    for b, f in zip(B, asc):
        nb = min(len(b), k)
        res.append((b[:nb] + f[:max(0, k - nb)])[:k])
    return res


def splice_probe(B, asc, wins, k):
    """v313 三区：头 = 升序表[0:ch]，尾 = 从 xbe 回绕（C ++ A），ch = min(|B|, k)"""
    res = []
    for b, f, (xb, xbe) in zip(B, asc, wins):
        ch = min(len(b), k)
        tail = [j for j in f if j >= xbe] + [j for j in f if j < xb]
        res.append((f[:ch] + tail[:max(0, k - ch)])[:k])
    return res


def windows(c, bx, by):
    """出厂的窗映射（py -> 批号，越界钳末批 v318）。这一段已由 G1/G2/G3 单独验证过，
    这里只是给 R 列拼接"尾段"用，不承担语义裁决。"""
    px = [int(v) for v in np.asarray(c.ptr_x).reshape(-1)]
    py = [int(v) for v in np.asarray(c.ptr_y).reshape(-1)]
    m = int(c.y.shape[0])
    out = []
    b = 0
    for i in range(m):
        while b + 1 < len(py) - 1 and py[b + 1] <= i:
            b += 1
        be = min(b, bx - 1)
        out.append((px[be], px[be + 1]))
    return out


'''
s = s[:i0] + new_funcs + s[i1:]

# ---- 2) 换掉整段 R 列 oracle ----
a = s.index('        # ---- R 列 ----')
b = s.index('        # 非门禁读数')
new_block = '''        # ---- R 列（tools/radius_ref.py，冻结）：用格的拼接表达三段写序 ----
        # asc = 全数组 [0,n) 升序命中表，**与批无关** ⇒ 用"单批重标签"的用例取 full 格，
        #   这样完全绕开 beyond 口径（越界查询在默认格里是 empty，与出厂的"钳末批"不同）。
        single = REF._mk_case(c.x, c.y, c.r, k, [0, n], [0, m],
                              ignore_same=bool(c.ignore_same), dtype=c.dtype)
        asc = qlists(REF.golden(single, 'full-attr-global-scan'), k, m)
        wins = windows(c, bx, by)       # 出厂窗映射（只用于"尾段"的 C/A 切分）
        B = None
        if bx > 1 and by == bx:
            B = qlists(REF.golden(c, 'closed-attr-global-scan'), k, m)   # 无越界查询，格可直接用
        elif bx == 1 and by == 1:
            B = [[] for _ in range(m)]  # seg 关 ⇒ pass0 = [0,0) 为空
        elif bx == 1 and by > 1:
            B = asc                     # 钳末批 ⇒ 每个查询的窗都是 [0, n)
        if B is not None:
            exp_bhead = to_out(splice_bhead(B, asc, k), k, m)
            exp_wrap = to_out(asc if bx == 1
                              else qlists(REF.golden(c, 'wrap-attr-global-scan-beyondclamp'), k, m),
                              k, m)
            # G0：两个 oracle 直连（先证明 K 列 == R 列，V 列的不一致才能归因到 V）
            add('G0 K==R-wrap', exp_wrap, res[0])
            if not (bx == 1 and by > 1):
                add('G0b K==R-bhead', exp_bhead, res[1])
            add('G6 R-wrap', exp_wrap, res[4])
            if bx == 1 and by > 1:
                add('G7 R-bhead-clamp', exp_bhead, res[3])
            else:
                add('G4 R-bhead', exp_bhead, res[3])
            if not c.ignore_same:
                add('G5 R-probe', to_out(splice_probe(B, asc, wins, k), k, m), res[5])

'''
s = s[:a] + new_block + s[b:]
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('rewrote oracle block')
