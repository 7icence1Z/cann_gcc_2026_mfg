import io
p='ops/radius/v2262-us4-chunk/op_kernel/radius.cpp'
t=io.open(p,'r',encoding='utf-8',newline='').read()
old='        if (allFull) { break; }'
assert t.count(old)==1
t=t.replace(old,'        if (allFull || chunky) { break; }',1)   # 实验 B：永远只跑第 0 块
io.open(p,'w',encoding='utf-8',newline='\n').write(t)
print('patched: 只跑第 0 块')
