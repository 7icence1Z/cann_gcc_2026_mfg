import pathlib, hashlib
for n in (24, 32):
    d = pathlib.Path(f"ops/radius/v1700-bd{n}")
    if d.exists(): raise SystemExit(f"{d} already exists")
    import shutil; shutil.copytree("ops/radius/v1700-bd40", d)
    p = d / "op_host/radius.cpp"
    b = p.read_bytes()
    old = b"int32_t cap = wide_axis ? block_dim : 40;"
    new = ("int32_t cap = wide_axis ? block_dim : %d;" % n).encode()
    assert b.count(old) == 1, (n, b.count(old))
    b = b.replace(old, new)
    assert b"\r\n" not in b
    p.write_bytes(b)
    print(f"bd{n}: bytes={len(b)} md5={hashlib.md5(b).hexdigest().upper()}")
