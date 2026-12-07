# -*- coding: utf-8 -*-
"""一次性诊断：把 _tu_B.cpp 里池容量门前插一段 fprintf，打印 mxTot/run/nq。"""
import io
import re

P = 'build/v2013_csr/_csr40/_tu_B.cpp'
s = io.open(P, encoding='utf-8', newline='').read()
anchor = '    const int32_t neig = (DD == 2) ? 9 : 27;'
assert s.count(anchor) == 1, s.count(anchor)
dbg = anchor + """
    if (a.bid < 4) { std::fprintf(stderr, "DBG bid=%d mxTot=%d run=%d C=%d\\n", (int)a.bid, mxTot, run, (int)C); }
"""
io.open(P + '.dbg', 'w', encoding='utf-8', newline='\n').write(s.replace(anchor, dbg, 1))
print('wrote _tu_B.cpp.dbg')
