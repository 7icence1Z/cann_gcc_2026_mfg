# -*- coding: utf-8 -*-
import io
p = r"build\v2398_build.py"
t = io.open(p, encoding="utf-8", newline="").read()
old = """def gate(lineno_1based, old, new):
    i = lineno_1based - 1 + 7
    assert L[i].strip().startswith(old), "L%d: %r" % (lineno_1based, L[i][:120])
    L[i] = L[i].replace(old, new)"""
new = """def gate_second(old, new):
    '''把第二处（f16s 分支之后的那处 = !f16s 分支）换成 new。按内容定位，不按行号。'''
    hits = [i for i, s in enumerate(L) if s.strip() == old]
    assert len(hits) == 2, "命中 %d 处，期望 2: %r" % (len(hits), hits)
    print('    两处 %r 在源码行 %d / %d，改第二处' % (old, hits[0] + 1, hits[1] + 1))
    L[hits[1]] = L[hits[1]].replace(old, new)"""
assert t.count(old) == 1
t = t.replace(old, new)
old3 = """gate(5092, u'for (int32_t s = 0; s < nsl; ++s) {',
     u'for (int32_t s = 0; s < (poolSkip ? 1 : nsl); ++s) {')
# L5084 是 f16s 分支（c3 走），不动 —— 但为了「唯一变量」干净，确认它没被碰
assert L[5084 - 1 + 7].strip().startswith(u'for (int32_t s = 0; s < nsl; ++s)'), repr(L[5084-1+7])"""
new3 = """gate_second(u'for (int32_t s = 0; s < nsl; ++s) {',
            u'for (int32_t s = 0; s < (poolSkip ? 1 : nsl); ++s) {')"""
assert t.count(old3) == 1
t = t.replace(old3, new3)
b = t.encode("utf-8")
io.open(p, "wb").write(b)
print("patched %d B" % len(b))
