import re
L=open('ops/radius/v2174-add-i32-cid/op_kernel/radius.cpp',encoding='utf-8').read().splitlines()
for pat,name in [(r'u\.row32','row32'),(r'u\.tmp','tmp'),(r'u\.hits','hits'),(r'\bcidTab','cidTab')]:
    print('==== '+name)
    for i,l in enumerate(L,1):
        if 3400<i<5420 and re.search(pat,l) and not l.strip().startswith('//'):
            print(i, l.strip()[:150])
