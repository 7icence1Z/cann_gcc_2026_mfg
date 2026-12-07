import io,os,sys,subprocess
sys.stdout.reconfigure(encoding="utf-8")
HERE=os.path.abspath("build")
src=io.open(os.path.join(HERE,"_suite_vec.py"),encoding="utf-8").read().replace("sys.exit(main())","pass")
ns={"__name__":"_c","__file__":os.path.join(HERE,"_suite_vec.py")}
exec(compile(src,"x","exec"),ns)
ab=ns["ab"]
OUT=os.path.join(HERE,"v2158_verify")
SHIMTXT=io.open(os.path.join(HERE,"v2154_shim.h"),encoding="utf-8").read()
DRVTXT="\n".join(l for l in io.open(ab.DRV,encoding="utf-8").read().split("\n") if "shim_fp16.h" not in l)
CALL="        RadiusRunRange<DD, FP16>(a);"
SMALL=("        fprintf(stderr,\"ENTER DD=%d F=%d nq=%lld n=%lld k=%lld seg=%d bx=%lld by=%lld r=%g r2=%g m=%lld eF=%d\\n\",\n"
       "                (int)DD,(int)FP16,(long long)(a.q1-a.q0),(long long)a.n,(long long)a.k,(int)a.seg,\n"
       "                (long long)a.bx,(long long)a.by,(double)a.r,(double)a.r2,(long long)a.m,1);\n"
       "        if (!RadiusSmallDirect<DD, FP16>(a, a.q0, a.q1, 0, E, 0, E, true)) {\n"
       "            fprintf(stderr,\"REJECT DD=%d F=%d\\n\",(int)DD,(int)FP16);\n"
       "            RadiusRunRange<DD, FP16>(a);\n"
       "        } else { fprintf(stderr,\"TAKE DD=%d F=%d\\n\",(int)DD,(int)FP16); }")
core=ab.SIM.extract_core(os.path.join("ops","radius","v2158-us4-deep","op_kernel","radius.cpp"))
parts=[ab.SIM.PRELUDE,ab.SIM.HELPER,ab.SIM.HALF_REF,SHIMTXT,"using namespace AscendC;","#define RADIUS_HAVE_VEC 1",
       "static long long gA = 0;",core,DRVTXT.replace(CALL,SMALL)]
tu=os.path.join(OUT,"_tu_dbg.cpp"); io.open(tu,"w",encoding="utf-8",newline="\n").write("\n".join(parts))
exe=os.path.join(OUT,"_dbg.exe")
p=subprocess.run([ab.GXX,"-O2","-std=c++17","-w","-o",exe,tu],capture_output=True,text=True,encoding="utf-8",errors="replace")
print("rc",p.returncode); print((p.stdout or "")+(p.stderr or ""))
ab.CASE=os.path.join(OUT,"_case_dbg.txt")
for nm,kw in [("c7-sp-k32-nig-bx1by1",dict(n=1024,m=75,d=3,k=32,bx=1,by=1,ign=False,dtype="f16",seed=5,r=6.0,half=400)),
              ("c1-sp-k32-nig-bx1by1",dict(n=1024,m=75,d=3,k=32,bx=1,by=1,ign=False,dtype="f32",seed=5,r=6.0,half=400))]:
    _n,c=ab.case_of(nm,**kw)
    raw,err=ab.run(exe,c,os.path.join(OUT,"dbg.txt"),20)
    ln=[l for l in (err or "").split("\n") if l.startswith(("ENTER","REJECT","TAKE"))]
    print(nm, ln[:4])
