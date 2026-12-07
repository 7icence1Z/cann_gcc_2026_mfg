import difflib, io, sys
a = io.open('ops/radius/v2596-us4fast/op_kernel/radius.cpp', newline='').read().split('\n')
b = io.open('ops/radius/v2597-c3vec/op_kernel/radius.cpp', newline='').read().split('\n')
print("lines a=%d b=%d" % (len(a), len(b)))
sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
n=0
for tag,i1,i2,j1,j2 in sm.get_opcodes():
    if tag=='equal': continue
    n+=1
    print("### %s a[%d:%d] b[%d:%d]" % (tag,i1+1,i2,j1+1,j2))
    for k in range(i1, min(i2,i1+6)):
        print("  -%d %s" % (k+1, a[k][:150]))
    for k in range(j1, min(j2,j1+14)):
        print("  +%d %s" % (k+1, b[k][:150]))
print("hunks=",n)
