import hashlib, io, os
base = r"build\v414_faith"
for n in ("gen_kernel.py", "oracle.py", "driver.cpp", "radius_faith_a.cpp",
          "radius_faith_b.cpp", "radius_faith_a.host.cpp", "radius_faith_tiling.h"):
    p = os.path.join(base, n)
    b = io.open(p, "rb").read()
    print("%-26s %6d B  md5 %s" % (n, len(b), hashlib.md5(b).hexdigest()))
