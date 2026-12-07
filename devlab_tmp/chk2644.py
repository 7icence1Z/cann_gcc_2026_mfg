import io, hashlib, os, sys
base = sys.argv[1] if len(sys.argv) > 1 else r"D:\cann_gcc_2026_mfg\devlab_tmp\v2644-cubdump"
for rel in ["op_kernel/radius.cpp", "op_host/radius.cpp", "op_kernel/radius_tiling.h",
            "op_kernel/tiling_key_radius.h"]:
    p = os.path.join(base, rel)
    b = io.open(p, "rb").read()
    print("%-34s %7d B  crlf=%d  md5=%s" % (rel, len(b), b.count(b"\r\n"),
                                            hashlib.md5(b).hexdigest()))
