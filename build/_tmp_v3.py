import io,os,sys,hashlib,re
sys.stdout.reconfigure(encoding="utf-8")
for pkg in ("v2136-c2-thin-unlock","v2154-us4-turbo","v2158-us4-deep"):
    d="ops/radius/"+pkg
    print("=== "+pkg, "exists=",os.path.isdir(d))
    for r in ("op_kernel/radius.cpp","op_host/radius.cpp","op_kernel/radius_tiling.h","op_kernel/tiling_key_radius.h"):
        p=os.path.join(d,r)
        if os.path.isfile(p):
            b=io.open(p,"rb").read()
            print("   %-28s %7d B md5=%s"%(r,len(b),hashlib.md5(b).hexdigest()[:8].upper()))
        else:
            print("   MISSING",r)
