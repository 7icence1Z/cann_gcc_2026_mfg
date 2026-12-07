import io
p = 'build/v2295_stress.py'
s = io.open(p, encoding='utf-8', newline='').read()
a = """    if nfall != want_fall:
        bad.append('FALL=%d(want %d)' % (nfall, want_fall))
"""
b = """    if want_fall is None:
        if nfall <= 0:
            bad.append('no-fallback')
        if fallv != S.BN:
            bad.append('fall_flag=%d!=%d' % (fallv, S.BN))
    else:
        if nfall != want_fall:
            bad.append('FALL=%d(want %d)' % (nfall, want_fall))
"""
assert s.count(a) == 1
s = s.replace(a, b)

c = "        npass += 1 if run1(exe, name, c, k, ign, want_fall=0, want_sca=wsc) else 0"
d = ("        wf = None if name.startswith('fb-') else 0\n"
     "        npass += 1 if run1(exe, name, c, k, ign, want_fall=wf, want_sca=wsc) else 0")
assert s.count(c) == 1
s = s.replace(c, d)
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('patched stress')
