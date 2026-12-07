import difflib, sys
a=open("ops/radius/v2102-c3-csr-unlock/op_kernel/radius.cpp",encoding="utf-8").read().split(chr(10))
b=open("ops/radius/v2110-combo-us4-c6-runmerge/op_kernel/radius.cpp",encoding="utf-8").read().split(chr(10))
print("v2102 lines",len(a),"v2110 lines",len(b))
sm=difflib.SequenceMatcher(None,a,b)
n=0
for tag,i1,i2,j1,j2 in sm.get_opcodes():
    if tag!="equal":
        n+=1
        print("=== #%d %s v2102 %d-%d v2110 %d-%d"%(n,tag,i1+1,i2,j1+1,j2))
