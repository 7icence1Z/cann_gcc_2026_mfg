import shutil, hashlib, pathlib
src = pathlib.Path("ops/radius/v2072-t11-combo")
dst = pathlib.Path("ops/radius/v2075-c6-ubgrid")
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src, dst)
for p in sorted(dst.rglob("*")):
    if p.is_file():
        b = p.read_bytes()
        print(p.as_posix(), len(b), hashlib.md5(b).hexdigest()[:12], int(b.count(b"\r\n")))
