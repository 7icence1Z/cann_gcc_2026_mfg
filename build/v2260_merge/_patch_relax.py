# -*- coding: utf-8 -*-
import io

p = r'build\v2260_merge\run.py'
t = io.open(p, encoding='utf-8').read()
old = """    if relax_align:
        L6 = core.split('\\n')
        h6 = [i for i, l in enumerate(L6) if 'a.o0) & 63u' in l]
        assert len(h6) == 1, 'o0 64B 锚点 %d' % len(h6)
        i6 = h6[0]
        assert 'a.o1) & 63u' in L6[i6 + 1], 'o1 64B 锚点失配'
        L6[i6] = L6[i6].replace('& 63u', '& 31u')
        L6[i6 + 1] = L6[i6 + 1].replace('& 63u', '& 31u')
        core = '\\n'.join(L6)
"""
new = """    if relax_align:
        iaa = core.index('bool RadiusC6XWin')
        head6, fnc6 = core[:iaa], core[iaa:]
        L6 = fnc6.split('\\n')
        h6 = [i for i, l in enumerate(L6) if 'a.o0) & 63u' in l]
        assert len(h6) == 1, 'o0 64B 锚点 %d' % len(h6)
        i6 = h6[0]
        assert 'a.o1) & 63u' in L6[i6 + 1], 'o1 64B 锚点失配'
        L6[i6] = L6[i6].replace('& 63u', '& 31u')
        L6[i6 + 1] = L6[i6 + 1].replace('& 63u', '& 31u')
        core = head6 + '\\n'.join(L6)
"""
assert t.count(old) == 1, t.count(old)
io.open(p, 'w', encoding='utf-8', newline='\n').write(t.replace(old, new))
print('patched relax_align -> function scoped')
