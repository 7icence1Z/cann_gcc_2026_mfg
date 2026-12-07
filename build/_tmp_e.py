import io
p='ops/radius/v2262-us4-chunk/op_kernel/radius.cpp'
t=io.open(p,'r',encoding='utf-8',newline='').read()
reps=[
 ('                if (cap > (int32_t)selvs[t]) { cap = (int32_t)selvs[t]; }',
  '                cap = kk8i;'),
 ('                                tmpf.GetValue((uint32_t)(t * asw + s)) + (float)(int32_t)cbase);',
  '                                (float)(int32_t)selvs[t]);   // [E] 量 selvs[t]'),
]
for o,n in reps:
    assert t.count(o)==1, o
    t=t.replace(o,n,1)
io.open(p,'w',encoding='utf-8',newline='\n').write(t)
print('patched: 把 selvs[t] 写进输出')
