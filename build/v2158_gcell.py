import io,os,sys
sys.stdout.reconfigure(encoding="utf-8")
HERE=os.path.abspath("build")
src=io.open(os.path.join(HERE,"_suite_vec.py"),encoding="utf-8").read().replace("sys.exit(main())","pass")
ns={"__name__":"_c","__file__":os.path.join(HERE,"_suite_vec.py")}
exec(compile(src,"x","exec"),ns)
ab=ns["ab"]; REF=ab.REF
names=[c["name"] for c in REF.MATRIX]
exe=os.path.join(HERE,"v2158_verify","_v2158-us4-deep_NEW.exe")
OUT=os.path.join(HERE,"v2158_verify"); ab.CASE=os.path.join(OUT,"_case_probe.txt")
CASES=[
 ("c2-de-k32-nig-bx4by4",dict(n=1024,m=160,d=2,k=32,bx=4,by=4,ign=False,dtype="f32",seed=11,r=2.0,half=4)),
 ("c2-sp-k32-nig-bx4by4",dict(n=1024,m=160,d=2,k=32,bx=4,by=4,ign=False,dtype="f32",seed=12,r=6.0,half=400)),
 ("c2-de-k32-nig-bx4by2",dict(n=1024,m=160,d=2,k=32,bx=4,by=2,ign=False,dtype="f32",seed=13,r=2.0,half=4)),
 ("c2-de-k32-nig-bx2by4",dict(n=1024,m=160,d=2,k=32,bx=2,by=4,ign=False,dtype="f32",seed=14,r=2.0,half=4)),
]
for nm,kw in CASES:
    _nm,c=ab.case_of(nm,**kw)
    raw,err=ab.run(exe,c,os.path.join(OUT,"probe.txt"),20)
    t=raw.decode().split(); E=int(t[0]); r0=[int(x) for x in t[1:1+E]]; r1=[int(x) for x in t[1+E:1+2*E]]
    hits=sum(1 for j in r1 if j>=0)
    got=[]
    for cell in names:
        try: g=REF.golden(c,cell)
        except Exception: continue
        if g.shape[1]==E and r0==g[0].tolist() and r1==g[1].tolist(): got.append(cell)
    print(nm,"hits",hits); print("   ->",got)
