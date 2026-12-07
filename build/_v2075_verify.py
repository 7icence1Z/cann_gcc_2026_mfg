import pathlib, hashlib
p = pathlib.Path("build/v2075_ubgrid/DESIGN_STOP.md")
b = p.read_bytes()
print("report bytes", len(b), "CRLF", b.count(b"\r\n"), "ctrl", [c for c in b if c < 0x20 and c not in (10,13,9)])
print("pkg exists:", pathlib.Path("ops/radius/v2075-c6-ubgrid").exists())
for q in ["op_kernel/radius.cpp","op_host/radius.cpp","op_kernel/radius_tiling.h","op_kernel/tiling_key_radius.h"]:
    f = pathlib.Path("ops/radius/v2072-t11-combo")/q
    d = f.read_bytes()
    print(q, len(d), hashlib.md5(d).hexdigest()[:12], d.count(b"\r\n"))
