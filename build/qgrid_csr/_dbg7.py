import importlib.util, io, os, subprocess, sys
sys.stdout.reconfigure(encoding="utf-8")
ROOT=r"D:\cann_gcc_2026_mfg"
AB=os.path.join(ROOT,"build","research","2dtile","ab2dt.py")
spec=importlib.util.spec_from_file_location("ab2dt",AB); ab=importlib.util.module_from_spec(spec); spec.loader.exec_module(ab)
OUTD=os.path.join(ROOT,"build","research","2dtile","_suite")
ab.CASE=os.path.join(ROOT,"build","qgrid_csr","_dbg_case.txt")
tu0=io.open(os.path.join(OUTD,"_tu_v576-qgrid-csr_B.cpp"),encoding="utf-8").read()
exA=os.path.join(OUTD,"_v576-qgrid-csr_A.exe")
FLT="if (g0 * g0 + g1 * g1 > thc2) { continue; }"
MSK="if ((msk & (1u << (uint32_t)d)) == 0u) { continue; }"
variants={
 "nofilter":[(FLT,"if (false) { continue; }")],
 "nomask_nofilter":[(FLT,"if (false) { continue; }"),(MSK,"if (false) { continue; }")],
}
def build(tag,reps):
    tu=tu0
    for a,b in reps:
        assert tu.count(a)==1,(tag,a[:40],tu.count(a))
        tu=tu.replace(a,b)
    dst=os.path.join(ROOT,"build","qgrid_csr","_v_%s.cpp"%tag)
    io.open(dst,"w",encoding="utf-8",newline="\n").write(tu)
    exe=os.path.join(ROOT,"build","qgrid_csr","_v_%s.exe"%tag)
    p=subprocess.run([r"C:\mingw64\bin\g++.exe","-O2","-std=c++17","-w","-o",exe,dst],capture_output=True,text=True,encoding="utf-8",errors="replace")
    assert p.returncode==0,(p.stdout,p.stderr)
    return exe
def cmp(nm,n,m,d,k,r,half=400):
    _n,c=ab.case_of(nm,n,m,d,k,r,ign=False,dtype="f32",seed=11,same=False,half=half)
    oA=os.path.join(ROOT,"build","qgrid_csr","_a.txt"); ab.run(exA,c,oA,1)
    tA=io.open(oA,encoding="utf-8").read()
    for tag in list(variants)+["base"]:
        exe=os.path.join(OUTD,"_v576-qgrid-csr_B.exe") if tag=="base" else os.path.join(ROOT,"build","qgrid_csr","_v_%s.exe"%tag)
        oB=os.path.join(ROOT,"build","qgrid_csr","_b_%s.txt"%tag)
        ab.run(exe,c,oB,1)
        tB=io.open(oB,encoding="utf-8").read()
        tA2=tA.split(); tB2=tB.split(); E=int(tA2[0])
        a0=[int(x) for x in tA2[1:1+E]]; b0=[int(x) for x in tB2[1:1+E]]
        a1=[int(x) for x in tA2[1+E:1+2*E]]; b1=[int(x) for x in tB2[1+E:1+2*E]]
        print("  %-16s row0diff=%d row1diff=%d"%(tag,sum(1 for i in range(E) if a0[i]!=b0[i]),sum(1 for i in range(E) if a1[i]!=b1[i])))
for tag,reps in variants.items(): build(tag,reps)
print("== n2049-d2-k16"); cmp("n2049-d2-k16",2049,33,2,16,6.0)
print("== n2048-d2-k8"); cmp("n2048-d2-k8",2048,33,2,8,6.0)
