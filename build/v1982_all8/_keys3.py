import io,sys
sys.stdout.reconfigure(encoding='utf-8')
L=io.open('build/research/2dtile/ab2dt.py',encoding='utf-8',newline='').read().split('\n')
for i,l in enumerate(L,1):
    if l.startswith('def ') or 'bx' in l:
        print('%4d|%s'%(i,l))
