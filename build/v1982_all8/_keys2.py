import io, sys
sys.stdout.reconfigure(encoding='utf-8')
L=io.open('ops/radius/v1982-all8-record/op_kernel/radius.cpp',encoding='utf-8',newline='').read().split('\n')
for i,l in enumerate(L,1):
    if 'RadiusRunRange<' in l or 'RadiusRunSegs' in l:
        print('%4d|%s' % (i,l))
