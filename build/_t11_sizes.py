import hashlib, io, pathlib
ROOT = pathlib.Path(r"D:\cann_gcc_2026_mfg")
ops = ROOT/"ops"/"radius"
pkgs = ["v2058-t8-halo2d-ycast","v2063-c3-fast","v2066-c6-2dgrid","v2067-c4c5-2x","v2068-us4-fast","v2069-t10-combo","v2062-csr-prefix"]
files = ["op_host/radius.cpp","op_kernel/radius_tiling.h","op_kernel/tiling_key_radius.h","op_kernel/radius.cpp"]
for p in pkgs:
    d = ops/p
    if not d.exists(): print(p,"MISSING"); continue
    tot=0; parts=[]
    for f in files:
        b=(d/f).read_bytes(); tot+=len(b)
        parts.append("%s:%d/%s" % (f.split('/')[-1], len(b), hashlib.md5(b).hexdigest()[:10]))
    print("%-24s tot=%7d  %s" % (p, tot, "  ".join(parts)))
