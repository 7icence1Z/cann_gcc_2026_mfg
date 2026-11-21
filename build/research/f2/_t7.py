import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
import f2ab
nm, meta, c = f2ab.case_of('bnd-n2048-m33-k64', 2048, 33, 2, 64, 6.0, seed=7)
for col in ('A', 'C', 'E'):
    ex = f2ab.exe_for(col)
    raw, err = f2ab.run(ex, c, os.path.join(f2ab.OUTD, 'x7.%s.txt' % col))
    st = f2ab.parse_stat(err)
    print(col, {k: st.get(k) for k in ('get', 'set', 'vec', 'dc', 'gmsk', 'cmp', 'getGM', 'wrmCalls')})
