import difflib, io
a = io.open('ops/radius/v2596-us4fast/op_kernel/radius.cpp', newline='').read().split('\n')
b = io.open('ops/radius/v2597-c3vec/op_kernel/radius.cpp', newline='').read().split('\n')
def isc(s):
    t=s.strip()
    return (t.startswith('//')) or (t=='')
sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
for n,(tag,i1,i2,j1,j2) in enumerate(sm.get_opcodes()):
    if tag=='equal': continue
    dels=[a[k] for k in range(i1,i2)]
    ins=[b[k] for k in range(j1,j2)]
    code_del=[x for x in dels if not isc(x)]
    code_ins=[x for x in ins if not isc(x)]
    print("=== hunk %d %s  a[%d:%d] b[%d:%d]  codedel=%d codeins=%d" % (n,tag,i1+1,i2,j1+1,j2,len(code_del),len(code_ins)))
    if code_del or code_ins:
        for x in code_del: print("   - %s" % x[:170])
        for x in code_ins: print("   + %s" % x[:170])
