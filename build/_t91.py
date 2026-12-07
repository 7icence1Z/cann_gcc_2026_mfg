# -*- coding: utf-8 -*-
import io
p = r"build\v2398_build.py"
t = io.open(p, encoding="utf-8", newline="").read()
old = """    hits = [i for i, s in enumerate(L) if s.strip() == old]
    assert len(hits) == 2, "命中 %d 处，期望 2: %r" % (len(hits), hits)
    print('    两处 %r 在源码行 %d / %d，改第二处' % (old, hits[0] + 1, hits[1] + 1))
    L[hits[1]] = L[hits[1]].replace(old, new)"""
new = """    hits = [i for i, s in enumerate(L) if s.strip() == old]
    # 只挑「紧跟着 gSX 坐标 DMA」的那一处（= !f16s 分支，c4/c6 真走的路径）
    pick = [i for i in hits if any('gSX[' in L[j] for j in range(i + 1, min(i + 9, len(L))))]
    assert len(pick) == 1, "候选 %r / 选中 %r" % (hits, pick)
    print('    三处 %r 在源码行 %r，选中 %d（其后有 gSX）' % (old, [h + 1 for h in hits], pick[0] + 1))
    L[pick[0]] = L[pick[0]].replace(old, new)"""
assert t.count(old) == 1
t = t.replace(old, new)
b = t.encode("utf-8")
io.open(p, "wb").write(b)
print("patched %d B" % len(b))
