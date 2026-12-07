import pathlib, hashlib
p = pathlib.Path(r"ops\radius\v1701-bd21\op_host\radius.cpp")
b = p.read_bytes()
old = b"int32_t cap = wide_axis ? block_dim : 40;"
new = b"int32_t cap = wide_axis ? block_dim : 21;"
assert b.count(old) == 1, b.count(old)
b = b.replace(old, new)
assert b"\r\n" not in b
p.write_bytes(b)
print("patched bytes=", len(b), "md5=", hashlib.md5(b).hexdigest().upper())
