import difflib, io
def rd(p): return io.open(p, newline='').read().split('\n')
def isc(s):
    t=s.strip(); return t.startswith('//') or t==''
def show(x,y,label):
    a=rd(x); b=rd(y)
    sm=difflib.SequenceMatcher(None,a,b,autojunk=False)
    print("== %s" % label)
    for tag,i1,i2,j1,j2 in sm.get_opcodes():
        if tag=='equal': continue
        cd=[t for t in a[i1:i2] if not isc(t)]; ci=[t for t in b[j1:j2] if not isc(t)]
        if cd or ci:
            print("  %s a[%d:%d] b[%d:%d]" % (tag,i1+1,i2,j1+1,j2))
            for t in cd[:8]: print("    -",t[:120])
            for t in cdi[:8] if False else ci[:8]: print("    +",t[:120])
show('ops/radius/v2605-us4-break5/op_kernel/radius.cpp','ops/radius/v2596-us4fast/op_kernel/radius.cpp','v2605 vs v2596 (should be c3vec only)')
