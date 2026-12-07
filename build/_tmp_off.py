import io
p='ops/radius/v2262-us4-chunk/op_kernel/radius.cpp'
t=io.open(p,'r',encoding='utf-8',newline='').read()
old='const bool chunky = (!segA) && (nvf > CSU) && (nq <= (int64_t)Tb0);'
assert t.count(old)==1
t=t.replace(old,'const bool chunky = false && (!segA) && (nvf > CSU) && (nq <= (int64_t)Tb0);',1)
io.open(p,'w',encoding='utf-8',newline='\n').write(t)
print('patched: chunky=false')
