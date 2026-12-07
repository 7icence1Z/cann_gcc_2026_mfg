import io,sys,re
sys.stdout.reconfigure(encoding="utf-8")
pat=re.compile(r"\bpx\b|\bpy\b|GetValue|SetValue|SetFlag|WaitFlag|PipeBarrier|MTE2_V|selv|selCnt|svA|\bmkp\b|mkpi|GatherMask|Duplicate|for \(|SARGS|if \(")
for pkg,rng in (("v2136-c2-thin-unlock",(2610,2900)),("v2154-us4-turbo",(2630,2940))):
    L=io.open("ops/radius/%s/op_kernel/radius.cpp"%pkg,encoding="utf-8").read().split("\n")
    print("########",pkg)
    for i in range(rng[0]-1,rng[1]):
        t=L[i]; st=t.strip()
        if not st or st.startswith("//"): continue
        if pat.search(t): print("%5d %s"%(i+1,t.rstrip()[:112]))
