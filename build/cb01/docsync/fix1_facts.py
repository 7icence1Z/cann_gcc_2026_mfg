import io
p = 'FACTS.md'
t = io.open(p, encoding='utf-8', newline='').read()
NL = chr(10)

note_start = '**\u26a0\ufe0f \u53e3\u5f84\u6f84\u6e05\uff082026-11-26\uff0c\u522b\u518d\u628a 0.156 \u5f53\u786c\u4ef6\u5cf0\u503c\uff09\uff1a**'
note_start = '**\u26a0\ufe0f \u53e3\u5f84\u6f84\u6e05'
i = t.index(note_start)
j = t.index('\u21d2 \u4e24\u4e2a\u63cf\u8ff0**\u4e0d\u77db\u76fe**', i)
if not (i < j):
    raise SystemExit('bad order')
note = t[i:j]
t = t[:i] + t[j:]

anchor = '> **\u8981\u51cf\u7684\u662f"\u6570\u636e\u88ab\u91cd\u65b0\u6d17\u724c\u7684\u6b21\u6570\uff08lane \u6570 \u00d7 \u6b21\u6570\uff09"\uff0c\u4e0d\u662f"op \u7684\u6761\u6570"\uff0c\u4e5f\u4e0d\u662f"op \u7684\u957f\u5ea6"\u3002**'
k = t.index(anchor) + len(anchor)
t = t[:k] + NL + note.rstrip(NL) + NL + t[k:]

old = '- \u9010\u683c `blockDim` \u8868\u662f v589 \u7528\u5b9e\u6d4b\u8bfb\u6570\u62df\u5408\u51fa\u6765\u7684\uff08c1=16/c7=32/c2=8/c8=8/c3=16/ms \u6052\u6ee1\u6838\uff09\u3002'
add = (' **\u26a0\ufe0f 2026-11-26\uff1a\u8fd9\u5f20\u662f\u62df\u5408\u8868\uff0c\u4e0d\u662f\u73b0\u884c\u89c4\u5219** \u2014\u2014 '
       '\u73b0\u884c `cap` \u53ea\u7531 `wide_axis` \u51b3\u5b9a\uff1a**c3/c4/c5/c6 = 40\u3001c1/c2/c7/c8 = 20**'
       '\uff08`build/cb01/budget/REPORT.md` \u00a72.4\uff1b\u00a722.10(c)\uff09\u3002')
if t.count(old) != 1:
    raise SystemExit('anchor blockDim count=%d' % t.count(old))
t = t.replace(old, old + add, 1)

io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('ok, note chars =', len(note))
