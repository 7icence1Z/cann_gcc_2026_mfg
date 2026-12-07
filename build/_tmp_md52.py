import io,sys,hashlib,glob
sys.stdout.reconfigure(encoding="utf-8")
ps=sorted(glob.glob("ops/radius/v2158-us4-deep/**/*.*",recursive=True))
tot=0
for p in ps:
    if p.endswith(".md"): continue
    b=io.open(p,"rb").read(); tot+=len(b)
    print("%-52s %7d B CRLF=%d md5=%s"%(p.replace("\\","/"),len(b),b.count(b"\r\n"),hashlib.md5(b).hexdigest().upper()))
print("TOTAL 4 files =",tot)
k=io.open("ops/radius/v2158-us4-deep/op_kernel/radius.cpp",encoding="utf-8").read()
print("noinline=%d lines=%d  segA-alOK=%d"%(k.count("noinline"),k.count("\n")+1,k.count("alOK")))
