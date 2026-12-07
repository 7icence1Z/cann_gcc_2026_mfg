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
marks=[
 ("    if (wEnd > (188u * 1024u)) { return false; }",
  '    if (wEnd > (188u * 1024u)) { return false; }\n    fprintf(stderr, "ARM nx=%d s=%.4f nq=%lld kk=%lld n=%lld NC=%d\\n",(int)nx,(double)s,(long long)nq,(long long)kk,(long long)n,(int)NC); fflush(stderr);'),
 ("    const float r2 = a.r2;",
  '    const float r2 = a.r2;\n    fprintf(stderr, "  bs=%d nslot=%lld sbase=%lld\\n",(int)bs,(long long)nslot,(long long)sbase); fflush(stderr);'),
 ("    if (sk.burst) {",
  '    { long long f=0; for (int64_t q=0;q<nq;++q) f+=(long long)qct.GetValue((uint32_t)q); fprintf(stderr,"  hits=%lld\\n",f); fflush(stderr); }\n    if (sk.burst) {'),
]
for a,b in marks:
    assert body.count(a)==1,(a[:50],body.count(a))
    body=body.replace(a,b)
dst=os.path.join(ROOT,"build","qgrid_csr","_dbg_tu.cpp")
io.open(dst,"w",encoding="utf-8",newline="\n").write(head+body+tail)
exe=os.path.join(ROOT,"build","qgrid_csr","_dbg.exe")
p=subprocess.run([r"C:\mingw64\bin\g++.exe","-O2","-std=c++17","-w","-o",exe,dst],capture_output=True,text=True,encoding="utf-8",errors="replace")
assert p.returncode==0,(p.stdout,p.stderr)
CASES=[("n2049-d2-k16",2049,33,2,16,400),("n4097-d2-k8",4097,40,2,8,400),("n16385-d2-k32",16385,33,2,32,400),
       ("sparse-k64-d2-n2049",2049,33,2,64,400),("packmix-d2-n4097",4097,33,2,16,200),("n2048-d2-k8",2048,33,2,8,400)]
for nm,n,m,d,k,half in CASES:
    _n,c=ab.case_of(nm,n,m,d,k,6.0,ign=False,dtype="f32",seed=11,same=False,half=half)
    r_,e=ab.run(exe,c,os.path.join(ROOT,"build","qgrid_csr","_x.txt"),1)
    first=[l for l in (e or "").split("\n") if l.startswith("ARM") or l.startswith("  bs") or l.startswith("  hits")]
    print("%-22s %s"%(nm," | ".join(x.strip() for x in first) if first else "(arm declined)"))
