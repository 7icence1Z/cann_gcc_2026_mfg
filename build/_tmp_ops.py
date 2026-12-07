import io,sys,re
sys.stdout.reconfigure(encoding="utf-8")
FN={"v2136-c2-thin-unlock":(2289,2897),"v2154-us4-turbo":(2306,2940)}
OPS=["Adds","Muls","Mul","Mins","Maxs","Or","Cast","Duplicate","GatherMask","Gather","Select","CompareScalar","Compare","PipeBarrier<PIPE_V>","PipeBarrier<PIPE_ALL>","SetFlag","WaitFlag","DataCopyPad","DataCopy","SetValue","GetValue","ReduceSum","ShiftLeft","ShiftRight","And","Not","Sub","Add","Abs"]
for pkg,(a,b) in FN.items():
    L=io.open("ops/radius/%s/op_kernel/radius.cpp"%pkg,encoding="utf-8").read().split("\n")
    body=[l for l in L[a-1:b] if not l.strip().startswith("//")]
    print("=== %s  thin L%d-%d  (%d lines, code %d)"%(pkg,a,b,b-a+1,len(body)))
    for op in OPS:
        c=sum(1 for l in body if re.search(r"(?<![A-Za-z_])"+re.escape(op)+r"\s*\(", l))
        if c: print("   %-22s %d"%(op,c))
    print("   noinline(file)=",sum(1 for l in L if "noinline" in l),
          " PipeBarrier_ALL(file)=",sum(1 for l in L if "PIPE_ALL" in l))
