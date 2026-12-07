# -*- coding: utf-8 -*-
"""生成一个只跑 c3 形态（FP16·D=2·n>=8192·m<512·k=64 ⇒ RadiusGridScan）的探针套件。
不改 build/v2202_suite/run_suite.py（冻结）；只新增 run_c3gs.py。"""
import io, hashlib

SRC = r'build\v2202_suite\run_suite.py'
DST = r'build\v2202_suite\run_c3gs.py'

t = io.open(SRC, 'r', encoding='utf-8', newline='').read()
i0 = t.index('CASES = [')
i1 = t.index('\n]\n', i0) + 3
new = """CASES = [
    # 只跑 c3 形态：n>=8192 ⇒ wide_axis=1 ⇒ SMALL_US=0；m<512 ⇒ CSR 门拒；
    # k=64>32 ⇒ Tile4Scan 运行时拒 ⇒ 唯一落点 RadiusGridScan<2,true>（本包新分支）
    ('gs-c3-d2k64-f16',      16385,   33,   2, 64, 6.0, 'f16', 0, False, 400, 1, 1, (1, 40)),
    ('gs-c3-d2k64-f16-n40k', 40961,   33,   2, 64, 6.0, 'f16', 0, False, 400, 1, 1, (40,)),
]
"""
t = t[:i0] + new + t[i1:]
assert 'gs-c3-d2k64-f16' in t
io.open(DST, 'w', encoding='utf-8', newline='\n').write(t)
print('wrote', DST, 'md5', hashlib.md5(open(DST, 'rb').read()).hexdigest())
