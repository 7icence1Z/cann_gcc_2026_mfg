# -*- coding: utf-8 -*-
# `fast` 预测必须扣掉「尾组 < 4 ⇒ 落回全慢路」的那部分查询：
#   `GRP = 16`：16 宽主循环覆盖 ⌊gn/16⌋ 个满组；尾组 r 条先走 8 宽（r>=8），
#   余下 r-8 条再走 4 宽（>=4），**剩下的 <4 条不置位**（故意保留给原慢路，语义不变）。
#   所以 `fastMask` 只可能覆盖前 `covered(m)` 条查询 ⇒ 预测也只能在这段上求和。
#   第一版把整段 m 都算进去，于是 m=63（尾组 3 条）/m=17（尾 1 条）等差 1~3 条，误报 10 例。
import io
import pathlib

p = pathlib.Path(__file__).resolve().parent / 'gate_v2085_c6.py'
s = p.read_text(encoding='utf-8')

anchor = "def fast_pred(c, B1):"
assert s.count(anchor) == 1

helper = '''def covered_queries(m):
    """`fastMask` 的**可能覆盖**上限：满 16 组 + 尾组 8 宽 + 尾组 4 宽，剩余 <4 条故意落慢路。"""
    covered = (m // 16) * 16
    r = m - covered
    if r >= 8:
        covered += 8
        r -= 8
        if r >= 4:
            covered += 4
    elif r >= 4:
        covered += 4
    return covered


'''
s = s.replace(anchor, helper + anchor, 1)

old = "                pred_fast = int(fast_pred(c, 256).sum())"
new = ("                pred_fast = int(fast_pred(c, 256)[:covered_queries(m)].sum())")
assert s.count(old) == 1
s = s.replace(old, new)

io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('预测已按 covered_queries(m) 截断')
