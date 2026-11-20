# -*- coding: utf-8 -*-
"""重写 xcheck.py 的 R 列：改用 k=n 的参考用例取**完整**命中表，避免 k 截断丢元素"""
import io

p = 'build/research/vecseg/xcheck.py'
s = io.open(p, encoding='utf-8', newline='').read()

# ---- 1) 三个拼接函数重写（B 自己按窗算，全部按 k 前缀截断）----
i0 = s.index('def splice_bhead(')
i1 = s.index('def main():')
new_funcs = '''def splice_bhead(B, asc, k):
    """出厂写序（bhead=1）的可证等价式：L = (B ++ A ++ B ++ C)[:k] = (B ++ 升序表)[:k]
       —— 因为 A ++ B ++ C 恰好就是全数组升序表（DESIGN §a 引理 1）"""
    res = []
    for b, f in zip(B, asc):
        res.append((b + f)[:k])
    return res


def splice_probe(B, asc, wins, k):
    """v313 三区：头 = 升序表[0:ch]，尾 = 从 xbe 回绕（C ++ A），ch = min(|B|, k)"""
    res = []
    for b, f, (xb, xbe) in zip(B, asc, wins):
        if xbe <= xb:                      # 版本分支：xbe<=xb 时出厂退化成 bhead 路径
            res.append((b + f)[:k])
            continue
        ch = min(len(b), k)
        tail = [j for j in f if j >= xbe] + [j for j in f if j < xb]
        res.append((f[:ch] + tail[:max(0, k - ch)])[:k])
    return res


def windows(c, bx, by):
    """出厂的窗映射（py -> 批号，越界钳末批 v318）。只负责"窗"，不承担命中判定。"""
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

# ---- 2) 重写 R 列块 ----
a = s.index('        # ---- R 列（tools/radius_ref.py，冻结）')
b = s.index('        # 非门禁读数')
new_block = '''        # ---- R 列（tools/radius_ref.py，冻结）----
        # 关键技巧：参考用例用 kref = n 造（一条查询最多命中 n 个点 ⇒ kref=n 截不断），
        #   拿到**完整**命中表后再由我们按 k 前缀截断 ⇒ 绕开"k 截断丢尾元素"这个假阳性来源。
        kref = max(n, 1)
        px = [int(v) for v in np.asarray(c.ptr_x).reshape(-1)]
        py = [int(v) for v in np.asarray(c.ptr_y).reshape(-1)]
        cin = REF._mk_case(c.x, c.y, c.r, kref, px, py, ignore_same=bool(c.ignore_same),
                           dtype=c.dtype)
        single = REF._mk_case(c.x, c.y, c.r, kref, [0, n], [0, m],
                              ignore_same=bool(c.ignore_same), dtype=c.dtype)
        asc = qlists(REF.golden(single, 'full-attr-global-scan'), kref, m)   # 全数组升序，完整
        wins = windows(c, bx, by)
        B = [[j for j in f if xb <= j < xbe] for f, (xb, xbe) in zip(asc, wins)]
        exp_bhead = to_out(splice_bhead(B, asc, k), k, m)
        exp_wrap = to_out([(f if bx == 1 else w)[:k] for f, w in
                           zip(asc, qlists(REF.golden(cin,
                                'wrap-attr-global-scan-beyondclamp'), kref, m))], k, m)
        # G0：两个 oracle 直连（先证明 K 列 == R 列，V 列的不一致才能归因到 V）
        add('G0 K==R-wrap', exp_wrap, res[0])
        add('G0b K==R-bhead', exp_bhead, res[1])
        add('G4 R-bhead', exp_bhead, res[3])
        add('G6 R-wrap', exp_wrap, res[4])
        if not c.ignore_same:
            add('G5 R-probe', to_out(splice_probe(B, asc, wins, k), k, m), res[5])
        if bx > 1 and by == bx:   # 无越界查询 ⇒ closed 格与我们的窗映射必须逐字一致
            clo = qlists(REF.golden(cin, 'closed-attr-global-scan'), kref, m)
            groups.append('G0c wins==closed')
            if clo != B:
                fails.append('%-22s %s 窗映射与 closed 格不一致' % ('G0c wins==closed', cname))

'''
s = s[:a] + new_block + s[b:]
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('rewrote oracle block v2')
