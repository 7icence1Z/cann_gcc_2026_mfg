import hashlib, os, pathlib
root = pathlib.Path(r"D:\cann_gcc_2026_mfg")
pkg = root / "ops" / "radius" / "v870-slim-mech"
for p in sorted(pkg.rglob("*")):
    if p.is_file():
        b = p.read_bytes()
        print(f"{p.relative_to(root)}  {len(b)}  md5={hashlib.md5(b).hexdigest().upper()}  crlf={b.count(b'\\r\\n')}")
print("---- v940 for comparison")
p = root / "ops" / "radius" / "v940-c2vec" / "op_kernel" / "radius.cpp"
b = p.read_bytes()
print("v940 kernel", len(b), hashlib.md5(b).hexdigest().upper(), "crlf", b.count(b"\r\n"))
