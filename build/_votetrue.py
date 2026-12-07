import io
P = r'ops\radius\v2277-flat-idx\op_kernel\radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()
io.open(P + '.bakv', 'w', encoding='utf-8', newline='\n').write(s)
old = '    if (all) { return false; }'
assert s.count(old) == 1
s = s.replace(old, '    (void)all;', 1)
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('vote forced true, %d B' % len(s.encode()))
