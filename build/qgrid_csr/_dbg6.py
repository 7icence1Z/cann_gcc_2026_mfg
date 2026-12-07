import importlib.util, os, sys, io
sys.stdout.reconfigure(encoding="utf-8")
ROOT=r"D:\cann_gcc_2026_mfg"
AB=os.path.join(ROOT,"build","research","2dtile","ab2dt.py")
spec=importlib.util.spec_from_file_location("ab2dt",AB); ab=importlib.util.module_from_spec(spec); spec.loader.exec_module(ab)
OUTD=os.path.join(ROOT,"build","research","2dtile","_suite")
ab.CASE=os.path.join(ROOT,"build","qgrid_csr","_dbg_case.txt")
exA=os.path.join(OUTD,"_v576-qgrid-csr_A.exe"); exB=os.path.join(OUTD,"_v576-qgrid-csr_B.exe")
def one(nm,n,m,d,k,r,half=400):
    _n,c=ab.case_of(nm,n,m,d,k,r,ign=False,dtype="f32",seed=11,same=False,half=half)
    oA=os.path.join(ROOT,"build","qgrid_csr","_a.txt"); oB=os.path.join(ROOT,"build","qgrid_csr","_b.txt")
    rA,_=ab.run(exA,c,oA,1); rB,_=ab.run(exB,c,oB,1)
    tA=io.open(oA,encoding="utf-8").read().split(); tB=io.open(oB,encoding="utf-8").read().split()
    E=int(tA[0]); print("==",nm,"E=",E,"m=",m,"K=",k)
    a0=[int(x) for x in tA[1:1+E]]; a1=[int(x) for x in tA[1+E:1+2*E]]
    b0=[int(x) for x in tB[1:1+E]]; b1=[int(x) for x in tB[1+E:1+2*E]]
    nq=m
    for q in range(nq):
        la=[a1[q*k+t] for t in range(k) if a1[q*k+t]>=0]
        lb=[b1[q*k+t] for t in range(k) if b1[q*k+t]>=0]
        if la!=lb:
            print(" q=%d A(%d)=%s"%(q,len(la),la[:12]))
            print("       B(%d)=%s"%(len(lb),lb[:12]))
            if len(la)>0 and len(lb)>0:
                sa,sb=set(la),set(lb)
                print("       A-B=%s  B-A=%s"%(sorted(sa-sb)[:8],sorted(sb-sa)[:8]))
            if q>6: print("       ..."); break
    print(" row0 差异数=%d"%sum(1 for i in range(E) if a0[i]!=b0[i]))
one("n2049-d2-k16",2049,33,2,16,6.0)
one("sparse-k128-d2-n2049",2049,33,2,128,6.0)
