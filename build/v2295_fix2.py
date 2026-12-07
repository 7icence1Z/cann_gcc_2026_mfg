import io
p = 'build/v2295_apply.py'
s = io.open(p, encoding='utf-8', newline='').read()
a = "'        a.n >= 8192 && a.n <= 65536) {\\n'"
b = "'        a.n >= 2048 && a.n <= 65536) {\\n'"
print('gate hits', s.count(a))
s = s.replace(a, b)
s = s.replace("'    //   n >= 8192 ", "'    //   n >= 2048 ")
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)

p2 = 'build/v2295_stress.py'
t = io.open(p2, encoding='utf-8', newline='').read()
c = "    if fallv != 0:\n        bad.append('fall_flag=%d' % fallv)"
print('fall hits', t.count(c))
t = t.replace(c, "    if want_fall == 0 and fallv != 0:\n        bad.append('fall_flag=%d' % fallv)")
io.open(p2, 'w', encoding='utf-8', newline='\n').write(t)
print('ok')
