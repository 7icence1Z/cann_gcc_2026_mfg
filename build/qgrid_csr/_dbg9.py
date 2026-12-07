import importlib.util, io, os, subprocess, sys
sys.stdout.reconfigure(encoding="utf-8")
ROOT=r"D:\cann_gcc_2026_mfg"
OUTD=os.path.join(ROOT,"build","research","2dtile","_suite")
AB=os.path.join(ROOT,"build","research","2dtile","ab2dt.py")
spec=importlib.util.spec_from_file_location("ab2dt",AB); ab=importlib.util.module_from_spec(spec); spec.loader.exec_module(ab)
ab.CASE=os.path.join(ROOT,"build","qgrid_csr","_dbg_case.txt")
tu=io.open(os.path.join(OUTD,"_tu_v576-qgrid-csr_B.cpp"),encoding="utf-8").read()
i0=tu.index("bool RadiusQGridCsr"); i1=tu.index("#endif  // RADIUS_HAVE_VEC", i0)
head, body, tail = tu[:i0], tu[i0:i1], tu[i1:]
a="    const float r2 = a.r2;"
b=('    const float r2 = a.r2;\n'
   '    fprintf(stderr,"PARTS cap=%d a0=%lld b0=%lld a1=%lld b1=%lld sba=%d nsb=%d alb=%d obs=%lld nslot=%lld\\n",'
   '(int)(nslot<=QG_SLOTCAP),(long long)(a0<=sbase),(long long)(b0>=sbase+nslot),(long long)(a1<=sbase),(long long)(b1>=sbase+nslot),'
   '(int)(((sbase*8)&31)==0),(int)(((nslot*8)&31)==0),(int)((reinterpret_cast<uint64_t>(a.o0)&31u)==0),(long long)(nslot*8),(long long)nslot); fflush(stderr);')
assert body.count(a)==1
body=body.replace(a,b)
dst=os.path.join(ROOT,"build","qgrid_csr","_dbg_tu.cpp")
io.open(dst,"w",encoding="utf-8",newline="\n").write(head+body+tail)
exe=os.path.join(ROOT,"build","qgrid_csr","_dbg.exe")
p=subprocess.run([r"C:\mingw64\bin\g++.exe","-O2","-std=c++17","-w","-o",exe,dst],capture_output=True,text=True,encoding="utf-8",errors="replace")
assert p.returncode==0,(p.stdout,p.stderr)
for nm,n,m,d,k,half in [("sparse-k64-d2-n2049",2049,33,2,64,400),("n2049-d2-k16",2049,33,2,16,400)]:
    _n,c=ab.case_of(nm,n,m,d,k,6.0,ign=False,dtype="f32",seed=11,same=False,half=half)
    r_,e=ab.run(exe,c,os.path.join(ROOT,"build","qgrid_csr","_x.txt"),1)
    print(nm, [l for l in (e or "").split("\n") if l.startswith("PARTS")])
