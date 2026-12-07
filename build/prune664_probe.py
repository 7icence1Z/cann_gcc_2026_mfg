import sys, re
p = 'ops/radius/v648-finegate/op_kernel/radius.cpp'
b = open(p, 'rb').read()
s = b.decode('utf-8')
lines = s.split('\n')
trail_chars = 0
trail_lines = 0
for l in lines:
    t = l.strip()
    if t.startswith('//'):
        continue
    if '//' in l:
        i = l.index('//')
        trail_chars += len(l) - i
        trail_lines += 1
print('trailing comment chars', trail_chars, 'lines', trail_lines)
print('__LINE__ present:', '__LINE__' in s)
print('url-ish lines:', [l for l in lines if '://' in l][:3])
q = [l for l in lines if '"' in l and '//' in l]
print('quotes-with-slash lines:', len(q))
for l in q[:5]:
    print('   ', l[:110])
