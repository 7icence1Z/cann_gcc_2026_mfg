# -*- coding: utf-8 -*-
# 把 mk_v340.py 的 NEW 体与磁盘上已修好的 kernel 对齐（并让它顺带删死代码）。
# 只读 kernel、只写 mk_v340.py 自身；不碰任何提交面文件。
import io
import hashlib

K = 'ops/radius/v340-gridgm/op_kernel/radius.cpp'
G = 'build/research/norecheck/mk_v340.py'
Q = "'''"

k = io.open(K, 'r', encoding='utf-8', newline='').read()
i0 = k.find('template <int DD>\n__aicore__ inline bool RadiusGridScan(')
i1 = k.rfind('\n#endif  // RADIUS_HAVE_VEC')
assert i0 > 0 and i1 > i0, (i0, i1)
NEW = k[i0:i1]
assert "GatherMask" in NEW and "CreateVecIndex(ixs, (int32_t)0, (uint32_t)NB)" in NEW

g = io.open(G, 'r', encoding='utf-8', newline='').read()
a = g.find('NEW = r' + Q)
assert a > 0, 'NEW literal not found'
b = g.find(Q, a + 10)
assert b > a, 'closing quotes not found'
g2 = g[:a] + 'NEW = r' + Q + NEW + Q + g[b + 3:]

old_line = '    new_src = src[:i0] + NEW + src[i1:]'
assert g2.count(old_line) == 1, g2.count(old_line)
add = old_line + '''

    # 顺带删掉 r1 查出的死代码（RadiusGridAdv / RadiusGridWinCnt：全文件无调用点）
    d0 = new_src.find("// 逐路推进：把 ccur 推到本格内下一个**真命中**处")
    d1 = new_src.find("// 主扫描。返回 false")
    if d0 > 0 and d1 > d0:
        new_src = new_src[:d0] + new_src[d1:]'''
g2 = g2.replace(old_line, add)
io.open(G, 'w', encoding='utf-8', newline='\n').write(g2)
d = g2.encode('utf-8')
print('gen bytes=%d md5=%s' % (len(d), hashlib.md5(d).hexdigest().upper()))
