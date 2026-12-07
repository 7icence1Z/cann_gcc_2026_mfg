import importlib.util, os, subprocess, sys, io
sys.stdout.reconfigure(encoding="utf-8")
ROOT=r"D:\cann_gcc_2026_mfg"
AB=os.path.join(ROOT,"build","research","2dtile","ab2dt.py")
spec=importlib.util.spec_from_file_location("ab2dt",AB); ab=importlib.util.module_from_spec(spec); spec.loader.exec_module(ab)
OUTD=os.path.join(ROOT,"build","research","2dtile","_suite")
ab.CASE=os.path.join(OUTD,"_dbg_case.txt")
exA=os.path.join(OUTD,"_v576-qgrid-csr_A.exe"); exB=os.path.join(OUTD,"_v576-qgrid-csr_B.exe")
for nm,n,m,d,k,r,half in [("n4097-d2-k8",4097,40,2,8,6.0,400),("n16385-d2-k32",16385,33,2,32,6.0,400),("sparse-k64",2049,33,2,64,6.0,400)]:
    _n,c=ab.case_of(nm,n,m,d,k,r,ign=False,dtype="f32",seed=11,same=False,half=half)
    for tag,ex in (("A",exA),("B",exB)):
        r,e=ab.run(ex,c,os.path.join(OUTD,"_dbg_%s_%s.txt"%(nm,tag)),1)
        print(tag,nm,"rc-none" if r is None else "ok", len(r) if r else 0)
        p=subprocess.run([ex,ab.CASE,os.path.join(OUTD,"_dbg2.txt"),"1","1","0","0","0"],capture_output=True,text=True,encoding="utf-8",errors="replace")
        print("   rc=%d stderr=%r"%(p.returncode,(p.stderr or "")[:300]))
