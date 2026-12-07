import importlib.util, os, sys, io
sys.stdout.reconfigure(encoding="utf-8")
ROOT=r"D:\cann_gcc_2026_mfg"
AB=os.path.join(ROOT,"build","research","2dtile","ab2dt.py")
spec=importlib.util.spec_from_file_location("ab2dt",AB); ab=importlib.util.module_from_spec(spec); spec.loader.exec_module(ab)
OUTD=os.path.join(ROOT,"build","research","2dtile","_suite")
ab.CASE=os.path.join(OUTD,"_dbg_case.txt")
exA=os.path.join(OUTD,"_v576-qgrid-csr_A.exe"); exB=os.path.join(OUTD,"_v576-qgrid-csr_B.exe")
def dump(nm,n,m,d,k,r,half=400,show=6):
    _n,c=ab.case_of(nm,n,m,d,k,r,ign=False,dtype="f32",seed=11,same=False,half=half)
    oA=os.path.join(OUTD,"_d_%s.A.txt"%nm); oB=os.path.join(OUTD,"_d_%s.B.txt"%nm)
    rA,_=ab.run(exA,c,oA,1); rB,_=ab.run(exB,c,oB,1)
    tA=io.open(oA,encoding="utf-8").read().split(); tB=io.open(oB,encoding="utf-8").read().split()
    E=int(tA[0]); print("==",nm,"E=",E)
    a0=[int(x) for x in tA[1:1+E]]; a1=[int(x) for x in tA[1+E:1+2*E]]
    b0=[int(x) for x in tB[1:1+E]]; b1=[int(x) for x in tB[1+E:1+2*E]]
    print(" A q0..q2 row0:",a0[:3*k]," row1:",a1[:3*k])
    print(" B q0..q2 row0:",b0[:3*k]," row1:",b1[:3*k])
    nd=sum(1 for i in range(E) if a0[i]!=b0[i] or a1[i]!=b1[i])
    print(" diff slots=%d / %d"%(nd,E))
    # 空槽统计
    eA_=sum(1 for i in range(E) if a0[i]==-1 and a1[i]==-1); eB_=sum(1 for i in range(E) if b0[i]==-1 and b1[i]==-1)
    print(" empty A=%d B=%d"%(eA_,eB_))
dump("n2048-d2-k8",2048,33,2,8,6.0)
dump("packofl-d2-n4097",4097,33,2,16,6.0,half=100)
dump("packmix-d2-n4097",4097,33,2,16,6.0,half=200)
