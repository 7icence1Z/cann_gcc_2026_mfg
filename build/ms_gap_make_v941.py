"""Build ops/radius/v941-probe-rows2x from v870-slim-mech (single-variable probe).

Probe: run RadiusCellRows (the per-cell query-classification pass) TWICE.
  * deterministic: same input, same scratch, second pass overwrites with identical bytes
  * output byte-identical => precision must stay 1
  * extra cost = exactly one more classification sweep of a.m queries per cell
Writes with LF only.
"""
import hashlib, pathlib, shutil, sys

root = pathlib.Path(r"D:\cann_gcc_2026_mfg")
src = root / "ops" / "radius" / "v870-slim-mech"
dst = root / "ops" / "radius" / "v941-probe-rows2x"

OLD = b"            int size=RadiusCellRows<DD,FP16>(a,u,epoch,length,bin,width,cuts);\n"
NEW = (
    b"            //   [v941 \xc2\xb7 \xe6\x9c\xac\xe5\x8c\x85\xe5\x94\xaf\xe4\xb8\x80\xe5\x8f\x98\xe9\x87\x8f \xc2\xb7 \xe6\x8e\xa2\xe9\x92\x88]"
    b" classification pass run TWICE\n"
    b"            int size=RadiusCellRows<DD,FP16>(a,u,epoch,length,bin,width,cuts);\n"
    b"            size=RadiusCellRows<DD,FP16>(a,u,epoch,length,bin,width,cuts);\n"
)

if dst.exists():
    sys.exit("destination already exists: %s" % dst)

for p in sorted(src.rglob("*")):
    if p.is_file():
        q = dst / p.relative_to(src)
        q.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(p, q)

k = dst / "op_kernel" / "radius.cpp"
b = k.read_bytes()
if b.count(OLD) != 1:
    sys.exit("anchor count != 1: %d" % b.count(OLD))
b = b.replace(OLD, NEW)
if b"\r\n" in b:
    sys.exit("CRLF leaked in")
k.write_bytes(b)

print("kernel bytes %d (parent %d, delta %+d), cap 134104"
      % (len(b), (src / "op_kernel" / "radius.cpp").stat().st_size,
         len(b) - (src / "op_kernel" / "radius.cpp").stat().st_size))
print("md5", hashlib.md5(b).hexdigest().upper())
for p in sorted(dst.rglob("*")):
    if p.is_file():
        bb = p.read_bytes()
        print("  %-46s %7d  crlf=%d  md5=%s"
              % (str(p.relative_to(root)), len(bb), bb.count(b"\r\n"),
                 hashlib.md5(bb).hexdigest().upper()))
