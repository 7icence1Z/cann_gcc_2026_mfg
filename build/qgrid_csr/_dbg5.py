import importlib.util, os, sys, io
sys.stdout.reconfigure(encoding="utf-8")
ROOT=r"D:\cann_gcc_2026_mfg"
AB=os.path.join(ROOT,"build","research","2dtile","ab2dt.py")
spec=importlib.util.spec_from_file_location("ab2dt",AB); ab=importlib.util.module_from_spec(spec); spec.loader.exec_module(ab)
OUTD=os.path.join(ROOT,"build","research","2dtile","_suite")
ab.CASE=os.path.join(ROOT,"build","qgrid_csr","_dbg_case.txt")
exe=os.path.join(ROOT,"build","qgrid_csr","_dbg.exe")
for nm,n,m,d,k,r,half in [("packmix",4097,33,2,16,6.0,200),("packofl",4097,33,2,16,6.0,100)]:
    _n,c=ab.case_of(nm,n,m,d,k,r,ign=False,dtype="f32",seed=11,same=False,half=half)
    r_,e=ab.run(exe,c,os.path.join(ROOT,"build","qgrid_csr","_dbg_%s.txt"%nm),1)
    print("==",nm,"ok" if r_ else "FAIL"); print(e[:1200])
