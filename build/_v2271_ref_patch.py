# -*- coding: utf-8 -*-
"""给 build/v2271_ref.py 加基线 A 列（本机脚手架，一次性）。"""
import io

P = r'build\v2271_ref.py'
s = io.open(P, encoding='utf-8', newline='').read()

s = s.replace("('ref-n2048-m8-ign', 2048, 8, 2, 64, 12.0, 'f16', 1, True, 10),",
              "('ref-n2048-ign', 2048, 2048, 2, 64, 12.0, 'f16', 1, True, 10),")
s = s.replace("    exB = g.compose('B')", "    exA = g.compose('A')\n    exB = g.compose('B')")
s = s.replace("""        rB, eB = g.ab.run(exB, c, oB, BN)""",
              """        rB, eB = g.ab.run(exB, c, oB, BN)
        oA = os.path.join(g.OUTD, '%s.%s.%d.A.txt' % (tag, name, BN))
        rA, eA = g.ab.run(exA, c, oA, BN)""")
old_print = """        print('== %-20s 进臂=%2d/40  命中/查询=%s  plane0 %s  plane1 %s'
              % (name, nq, ('%d..%d' % (min(nzs), max(nzs))) if nzs else '-',
                 'OK' if ok0 else 'BAD', 'OK' if ok1 else 'BAD'))"""
new_print = """        tA = (rA or '').split()
        a1 = (np.array([int(v) for v in tA[1 + per:1 + 2 * per]], dtype=np.int64)
              if len(tA) > per else None)
        okA1 = a1 is not None and bool(np.array_equal(a1, e1))
        eqAB = a1 is not None and bool(np.array_equal(a1, b1))
        print('== %-20s 进臂=%2d/40  命中=%s  B:plane0 %s plane1 %s | A:plane1 %s | A==B %s'
              % (name, nq, ('%d..%d' % (min(nzs), max(nzs))) if nzs else '-',
                 'OK' if ok0 else 'BAD', 'OK' if ok1 else 'BAD',
                 'OK' if okA1 else 'BAD', 'Y' if eqAB else 'N'))"""
assert old_print in s
s = s.replace(old_print, new_print)
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('patched ref script')
