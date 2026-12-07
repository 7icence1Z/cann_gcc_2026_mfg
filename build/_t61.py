# -*- coding: utf-8 -*-
import io, os, hashlib
d = r"ops\radius\v2345-veccost"
tot = 0
for f in ["op_kernel/radius.cpp", "op_host/radius.cpp", "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h"]:
    p = os.path.join(d, f.replace("/", os.sep))
    b = io.open(p, "rb").read()
    t = b.decode("utf-8", "replace")
    tot += len(b)
    print("%-38s %7d B  CRLF=%d FFFD=%d ctrl=%d md5=%s"
          % (f, len(b), t.count("\r\n"), t.count(u"\ufffd"),
             sum(1 for c in t if ord(c) < 32 and c not in "\n\t"),
             hashlib.md5(b).hexdigest()))
print("合计 %d B (上限 390*1024=%d) 余 %d" % (tot, 390*1024, 390*1024 - tot))
