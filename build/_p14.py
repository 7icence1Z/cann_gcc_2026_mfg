import io
t=io.open('ops/radius/v2032-csr-sortpool/op_kernel/radius.cpp',encoding='utf-8',newline='').read()
print('R" raw:', t.count('R"'))
ls=t.split('\n')
cm=[l for l in ls if l.lstrip().startswith('//')]
print('lines',len(ls),'comment-only',len(cm),'comment bytes',sum(len(l.encode())+1 for l in cm))
print('bs-cont', sum(1 for l in cm if l.rstrip().endswith('\\')))
