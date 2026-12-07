import io, re
t = io.open('FACTS.md', encoding='utf-8', newline='').read().split('\n')
buf = []
for i, l in enumerate(t):
    buf.append(f'{i+1}| {l}')
io.open('build/cb01/budget/_facts_all.txt', 'w', encoding='utf-8', newline='\n').write('\n'.join(buf))
print('lines', len(t))
