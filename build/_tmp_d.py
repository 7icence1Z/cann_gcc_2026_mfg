import io
p='ops/radius/v2262-us4-chunk/op_kernel/radius.cpp'
t=io.open(p,'r',encoding='utf-8',newline='').read()
o='                if (cap > (int32_t)selvs[t]) { cap = (int32_t)selvs[t]; }'
assert t.count(o)==1, t.count(o)
t=t.replace(o,'                // [实验 D] 忽略 selvs[t]',1)
io.open(p,'w',encoding='utf-8',newline='\n').write(t)
print('patched: 忽略 selvs[t]')
