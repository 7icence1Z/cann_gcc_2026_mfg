# -*- coding: utf-8 -*-
# 从 build/v2081_gate/_run_matrix.py 里**逐字**取出 `SORT_STUB`（v1932 排序族桩，
# 真机 8/8 Pass 的那一版），落成 build/v2083_gate/_sortstub.h 供本包 TU 复用。
# 为什么需要它：`build/research/2dtile/shim2dt.h` **没有排序模型**（AGENTS「仪器现状」明写），
# 而 v2083 的血统（v2072）kernel 里有 `RadiusSort256`/`MrgSort` ⇒ 不补这段本地编译不过。
# 冻结区：只读 v2081 的脚本，只写本目录。
import io
import os

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, '..', 'v2081_gate', '_run_matrix.py')
DST = os.path.join(HERE, '_sortstub.h')

src = io.open(SRC, 'r', encoding='utf-8').read()
cut = src.index('def compose(')
ns = {'__name__': 'sortstub_probe', '__file__': SRC}
exec(compile(src[:cut], SRC, 'exec'), ns)
stub = ns['SORT_STUB']

hdr = ('// 自动生成，勿手改（build/v2083_gate/_mk_sortstub.py）\n'
       '// 逐字取自 build/v2081_gate/_run_matrix.py 的 SORT_STUB（= v1932 排序族桩，真机 8/8 Pass）\n'
       '// 只补 `shim2dt.h` 缺的 Sort32 / MrgSort 族，本包不改它一个字。\n')
io.open(DST, 'w', encoding='utf-8', newline='\n').write(hdr + stub)
print('written %s (%d B)' % (DST, len((hdr + stub).encode('utf-8'))))
