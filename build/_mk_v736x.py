# -*- coding: utf-8 -*-
"""v736 的探针：armWorth=true ⇒ 29 例全部走臂，`RadiusCellExact` 的新两查询一批路径才真正被执行。"""
import io, os, shutil, hashlib

SRC = r"ops\radius\v736-qcells-exact2"
ARM_OLD = ("    bool armWorth = ((float)a.n * (0.156f - 6.0f / 128.0f) - 1400.0f\n"
           "                     - (float)a.n * 128.0f / (float)a.m) > 0.0f;\n")
ARM_NEW = "    bool armWorth = true;   // [探针] 强制进臂，只证语义\n"

for tag, subs in [("v736x-probe-exact2", [(ARM_OLD, ARM_NEW)])]:
    DST = os.path.join("ops", "radius", tag)
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    os.makedirs(DST)
    for f in ["op_kernel/radius.cpp", "op_kernel/radius_tiling.h",
              "op_kernel/tiling_key_radius.h", "op_host/radius.cpp"]:
        d = os.path.join(DST, f)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        shutil.copyfile(os.path.join(SRC, f), d)
    p = os.path.join(DST, "op_kernel/radius.cpp")
    t = io.open(p, encoding="utf-8", newline="").read()
    for old, new in subs:
        assert t.count(old) == 1, tag + " 锚点"
        t = t.replace(old, new)
    io.open(p, "w", encoding="utf-8", newline="").write(t)
    r = io.open(p, "rb").read()
    assert b"\r\n" not in r
    print("%-22s md5=%s  字节=%d" % (tag, hashlib.md5(r).hexdigest().upper(), len(r)))
