import io
p = 'build/v2230_s4/gate_v2249.py'
t = io.open(p, encoding='utf-8').read()
t = t.replace('v2249-c5-postsort-ins', 'v2258-c5-combo')
io.open('build/v2230_s4/gate_2258.py', 'w', encoding='utf-8', newline='\n').write(t)
print('cloned -> build/v2230_s4/gate_2258.py')
