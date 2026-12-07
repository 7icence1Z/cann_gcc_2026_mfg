import io,sys,hashlib
sys.stdout.reconfigure(encoding="utf-8")
for r in ("op_kernel/radius.cpp","op_host/radius.cpp","op_host/radius_tiling.h","op_kernel/tiling_key_radius.h"):
    b=io.open("ops/radius/v2158-us4-deep/"+r,"rb").read()
    print("%-30s %7d B  CRLF=%d  md5=%s"%(r,len(b),b.count(b"\r\n"),hashlib.md5(b).hexdigest().upper()))
k=io.open("ops/radius/v2158-us4-deep/op_kernel/radius.cpp",encoding="utf-8").read()
print("noinline=%d  lines=%d"%(k.count("__attribute__((noinline))")+k.count("noinline"),k.count("\n")+1))
