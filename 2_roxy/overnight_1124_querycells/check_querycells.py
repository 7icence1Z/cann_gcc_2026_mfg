"""Run the stock CPU gate in isolation, then check the candidate against a strict batch oracle."""
from pathlib import Path
import importlib.util
import shutil
import subprocess
import sys
import tempfile

import numpy as np


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
NAME = "v717-querycells"


def once(s, old, new):
    assert s.count(old) == 1, old
    return s.replace(old, new)


def diagnostic(root, ab):
    suite = root / "build/research/2dtile/_suite"
    s = (suite / f"_tu_{NAME}_B.cpp").read_text(encoding="utf8")
    s = "static long long g, v, live, issued, groups, yblocks, exact_calls, peak[8], sve, slow, stores, nqtotal; static int skew;\n" + s
    marks = [
        ("RadiusCellLoad<DD,FP16>(u, a.y,", "++yblocks; "),
        ("int used=0;", "++groups; nqtotal+=nq; "),
        ("RadiusCellLoad<DD,FP16>(u,a.x,", "++g; "),
        ("int end = used+(int)count;", "live += count; "),
        ("int64_t i = epoch + u.rows", "++v; issued+=used; exact_calls+=(used+2047)/2048; "),
    ]
    for token, prefix in marks:
        s = once(s, token, prefix + token)
    s = once(s,"const int64_t PAD = 64;","const int64_t room = 80;")
    s = once(s,"2 * PAD), 424242);", "2 * room), 424242);\n    const int64_t PAD=64+((64-(uintptr_t(big.data())&63))&63)/8+skew;")
    s = once(s,"    const int64_t col ", "    skew=argc>8?atoi(argv[8]):0; c.xbuf.resize(c.xbuf.size()+64);\n    const int64_t col ")
    # Count writes per slot in the new distributed arm. A duplicate owner writing the same
    # bytes would be invisible to the ordinary output comparison.
    anchor = "        RadiusRunRange<DD, FP16>(a);"
    s = once(s, anchor, """        long long old[]={g,v,live,issued,groups,yblocks,exact_calls,AscendC::g_n_set};
        auto oldreads=AscendC::g_n_get, oldrows=nqtotal;
        if(skew && a.k>=3) {
            auto saved=big;
            auto l=a.q0*a.k, h=a.q1*a.k;
            RadiusRunRange<DD,FP16>(a,a.q0,a.q1,l+1,h,l,h-1);
            for(int64_t s=0;s<E;++s) {
                if((s<l+1 || s>=h) && o0[s]!=saved[PAD+s])abort();
                if((s<l || s>=h-1) && o0[E+s]!=saved[PAD+E+s])abort();
            }
            std::copy(saved.begin(),saved.end(),big.begin());
        }
        auto before=big;
""" + anchor + """
        long long now[]={g,v,live,issued,groups,yblocks,exact_calls,AscendC::g_n_set};
        for(int t=0;t<8;++t) if(now[t]-old[t]>peak[t])peak[t]=now[t]-old[t];
        auto u=(9*DD+2+int(FP16))*(g-old[0])+(DD==3?10:7)*(exact_calls-old[6]);
        if(u>sve)sve=u;
        auto reads=AscendC::g_n_get-oldreads;
        if(reads>slow)slow=reads;
        auto writes=2*(nqtotal-oldrows)*a.k;
        if(writes>stores)stores=writes;
        for(int t=0;t<2*E;++t) if(before[PAD+t]!=424242 && big[PAD+t]!=before[PAD+t])abort();
""")
    # Instrument row ownership for every group, including rows with no hits.
    s = once(s,"int64_t slot=(epoch+u.rows.GetValue(first+q))*a.k;",
             "int64_t slot=(epoch+u.rows.GetValue(first+q))*a.k; if (++row_owners[slot/a.k]!=1) abort();")
    s = once(s,"    RadiusCellUB u;","    memset(AscendC::g_vec_ub+172*1024, 0x5a, 20*1024);\n    RadiusCellUB u;")
    pos=s.index("    return true;", s.index("    RadiusCellUB u;"))
    s=s[:pos]+"    for(int i=172*1024;i<192*1024;++i) if(AscendC::g_vec_ub[i]!=0x5a) abort();\n"+s[pos:]
    s = "#include <vector>\nstatic std::vector<int> row_owners;\n" + s
    s = once(s,"    const int64_t room = 80;", "    row_owners.assign(c.M,0);\n    const int64_t room = 80;")
    s = once(s,"    for (int64_t t = 0; t < PAD;", "    if(groups) for(int n:row_owners) if(n!=1)abort();\n    for (int64_t t = 0; t < PAD;")
    s = once(s,'    fprintf(stderr, "ST3 ', '''    fprintf(stderr,"WORK %lld %lld %lld %lld %lld %lld %lld",g,v,live,issued,groups,yblocks,exact_calls);
    for(auto n:peak)fprintf(stderr," %lld",n);
    fprintf(stderr," %lld %lld %lld",sve,slow,stores);
    fprintf(stderr,"\\n");
    fprintf(stderr, "ST3 ''')
    src=suite/"diagnostic.cpp"
    src.write_text(s, encoding="utf8")
    exe=src.with_suffix(".exe")
    subprocess.run([ab.GXX,"-O2","-std=c++17","-w",str(src),"-o",str(exe)],check=True)
    return exe


def parent_counts(root, ab):
    suite=root/"build/research/2dtile/_suite"
    s=(suite/f"_tu_{NAME}_B.cpp").read_text(encoding="utf8")
    s=once(s,ab.SIM.extract_core(HERE/NAME/"op_kernel/radius.cpp"),
           ab.SIM.extract_core(ROOT/"ops/radius/v648-finegate/op_kernel/radius.cpp"))
    token="                CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al);"
    s="static long long packs, pairs, maxpacks, maxpairs;\n"+once(s, token,
            "                ++packs; pairs+=nvu;\n"+token)
    anchor="        RadiusRunRange<DD, FP16>(a);"
    s=once(s,anchor,"        auto p=packs, l=pairs;\n"+anchor+
           "\n        if(packs-p>maxpacks)maxpacks=packs-p; if(pairs-l>maxpairs)maxpairs=pairs-l;")
    s=once(s,"const int64_t PAD = 64;","const int64_t room=80;")
    s=once(s,"2 * PAD), 424242);","2 * room), 424242);\n    const int64_t PAD=64+((64-(uintptr_t(big.data())&63))&63)/8;")
    s=once(s,"    const int64_t col ","    c.xbuf.resize(c.xbuf.size()+64);\n    const int64_t col ")
    s=once(s,'    fprintf(stderr, "ST3 ', '    fprintf(stderr,"PARENT %lld %lld %lld %lld\\n",packs,pairs,maxpacks,maxpairs);\n    fprintf(stderr, "ST3 ')
    path=suite/"parent.cpp"
    path.write_text(s,encoding="utf8")
    exe=path.with_suffix(".exe")
    subprocess.run([ab.GXX,"-O2","-std=c++17","-w",str(path),"-o",str(exe)],check=True)
    return exe


def oracle(x,y,px,py,r,k,ign):
    out=np.full((2,len(y),k),-1,np.int64)
    if r<=0:
        return out
    for b,(first,last) in enumerate(zip(py,py[1:])):
        if b+1>=len(px):
            break
        lo,hi=px[b:b+2]
        for i in range(first,last):
            diff=x[lo:hi]-y[i]
            sq=diff*diff
            ds=sq[:,0]+sq[:,1]
            if sq.shape[1]==3:
                ds+=sq[:,2]
            hits=np.flatnonzero(ds <= np.float32(r)*np.float32(r))+lo
            if ign:
                hits=hits[hits!=i]
            hits=hits[:k]
            out[0,i,:len(hits)]=i
            out[1,i,:len(hits)]=hits
    return out


def run_cases(root,ab,exe,parent):
    # Dimensions of synthetic proxies are inputs, never reconstructions of a hidden fixture.
    tests=[
        ("c1-proxy",447,75,3,32,"f32",20,.1,"normal",False),
        ("c2-cross",448,20,2,8,"f32",20,2,"multi",True),
        ("c3-proxy",4097,1025,2,64,"f16",40,.03,"normal",False),
        ("c4-proxy",20480,5120,2,64,"f32",40,.021,"normal",False),
        ("c5-proxy",61440,5100,3,64,"f16",40,.05,"normal",False),
        ("c6-proxy",6144,4096,2,32,"f32",40,.02,"normal",False),
        ("c7-proxy",447,75,3,32,"f16",20,.1,"normal",True),
        ("c8-missing",448,20,2,8,"f16",20,2,"missing",False),
        ("strict-empty",1031,513,3,8,"f16",20,2,"empty",True),
        ("rank-order",4097,513,3,8,"f16",20,.25,"order",True),
        ("closed-edge",4097,513,2,64,"f32",40,.25,"order",False),
        ("sparse-slab-tail",2049,513,3,64,"f16",20,.001,"normal",True),
        ("slab-exact",1024,512,2,8,"f32",20,.1,"normal",False),
        ("slab-below",1023,512,3,8,"f16",20,.1,"normal",False),
        ("zero-radius",2049,513,2,32,"f32",20,0,"normal",True),
        ("coincident",3073,513,2,16,"f32",20,.5,"coincident",True),
        ("packed-many",7169,513,3,64,"f16",20,2,"normal",True),
        ("epoch-tail",1025,8193,2,8,"f32",40,.03,"normal",False),
        ("unaligned",2049,513,2,16,"f32",20,.05,"skew",True),
        ("partial-word",2049,513,2,7,"f32",20,.05,"normal",False),
        ("subnormal-r2",2049,513,2,8,"f32",20,1e-30,"order",True),
        ("c5-one-percent",61440,5100,3,64,"f16",40,.134,"normal",False),
        ("c5-skew",61440,5100,3,64,"f16",40,.05,"cluster",False),
        ("c5-20core",61440,5100,3,64,"f16",20,.05,"normal",False),
        ("closed-shell",4097,513,2,16,"f32",20,.25,"shell",False),
        ("closed-shell-half",4097,513,3,16,"f16",40,.25,"shell",False),
    ]
    for name,n,m,d,k,dt,bn,r,mode,ign in tests:
        rng=np.random.default_rng(717)
        x=rng.random((n,d),dtype=np.float32)
        y=rng.random((m,d),dtype=np.float32)
        if mode=="cluster":
            y[:m*9//10]=.5+.01*y[:m*9//10]
        if mode=="order":
            y[0]=0
            x[:24]=0
            x[:24,0]=np.linspace(.25,0,24)
            x[24]=0
            x[24,0]=np.nextafter(np.float32(.25),np.float32(1))
        if mode=="coincident":
            x.fill(0); y.fill(0)
        if mode=="shell":
            typ=np.float16 if dt=="f16" else np.float32
            y[0]=0
            x.fill(8)
            for j,z in zip((0,32,2047,2048,4095,4096),(.25,np.nextafter(typ(.25),typ(1)),
                                                            -.25,0,np.nextafter(typ(.25),typ(0)),.25)):
                x[j]=0
                x[j,0]=z
        if dt=="f16":
            x=x.astype("f2").astype("f4"); y=y.astype("f2").astype("f4")
        px,py=[0,n],[0,m]
        if mode in ("multi","empty","missing"):
            py=[0,m//2,m] if mode!="empty" else [0,0,m//2,m]
            if mode=="empty":
                px=[0,n//3,n//3,n]
            if mode=="multi":
                px=[0,n//2,n]
        expected=oracle(x,y,px,py,r,k,ign)
        if mode=="order" and r==.25:
            assert expected[1,0,:8].tolist()==list(range(int(ign),8+int(ign)))
        if mode=="shell":
            assert expected[1,0,:6].tolist()==[0,2047,2048,4095,4096,-1]
        case=ab.REF._mk_case(x,y,r,k,px,py,ign,dt)
        ab.REF.dump_case(case,root/"case.txt")
        out=root/"out.txt"
        run=subprocess.run([str(exe),str(root/"case.txt"),str(out),"1",str(bn),"0","1","1",str(int(mode=="skew"))],capture_output=True,check=True)
        actual=np.fromstring(out.read_text(),sep=" ",dtype=np.int64)
        assert actual[0]==m*k and actual[1:].tobytes()==expected.tobytes(),name
        work=next(s for s in run.stderr.decode().splitlines() if s.startswith("WORK "))
        vals=list(map(int,work.split()[1:]))
        active=(m>=512 and n>=1024 and k%8==0 and mode not in ("empty","missing","multi","coincident","skew") and r>0)
        assert bool(vals[4])==active,(name,vals)
        baseline=""
        if name.startswith(("c3-","c4-","c5-","c6-","c2-","c8-")):
            compare=subprocess.run([str(parent),str(root/"case.txt"),str(out),"1",str(bn),"0","1",
                                    str(int(mode=="missing"))],capture_output=True,check=True)
            baseline=next(s for s in compare.stderr.decode().splitlines() if s.startswith("PARENT "))
            rows=np.fromstring(out.read_text(),sep=" ",dtype=np.int64)[1:]
            differences=np.count_nonzero(rows!=expected.reshape(-1))
            if mode in ("multi","missing"):
                assert differences>0,(name,"missing legacy counterexample")
            else:
                assert differences==0,(name,"parent diverged")
            baseline+=f" parent_mismatched_int64={differences}"
        print(f"{name} PASS {work} {baseline}",flush=True)
    print(f"PASS {len(tests)} independent oracle fixtures",flush=True)


def main():
    with tempfile.TemporaryDirectory(prefix="radius717-") as temp:
        root=Path(temp)
        for rel in ("build/_suite_vec.py","build/research/2dtile/ab2dt.py","build/research/2dtile/shim2dt.h",
                    "build/research/2dtile/drv.cpp","tools/radius_ref.py","tools/radius_hostsim.py"):
            dest=root/rel
            dest.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(ROOT/rel,dest)
        shutil.copytree(HERE/NAME,root/"ops/radius"/NAME)
        subprocess.run([sys.executable,"-X","utf8","-B","build/_suite_vec.py",NAME],cwd=root,check=True)
        spec=importlib.util.spec_from_file_location("ab",root/"build/research/2dtile/ab2dt.py")
        ab=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ab)
        run_cases(root,ab,diagnostic(root,ab),parent_counts(root,ab))


if __name__=="__main__":
    main()

