import difflib, io
p='ops/radius/v2095-combo-qbt-us4/op_kernel/radius.cpp'
c='ops/radius/v2099-c6-csr-unlock/op_kernel/radius.cpp'
a=io.open(p,newline='').read().split('\n'); b=io.open(c,newline='').read().split('\n')
d=[l for l in difflib.unified_diff(a,b,'parent','v2099',n=3,lineterm='')]
print('\n'.join(d))
