# -*- coding: utf-8 -*-
import io, os, shutil, hashlib, re
SRC = r"ops\radius\v2335-us4-fma"
DST = r"ops\radius\v2381-oa32"
if os.path.exists(DST):
    print("EXISTS already, abort"); raise SystemExit(1)
shutil.copytree(SRC, DST)
print("copied ->", DST)
P = os.path.join(DST, "op_kernel", "radius.cpp")
raw = io.open(P, "rb").read()
print("orig bytes=%d md5=%s" % (len(raw), hashlib.md5(raw).hexdigest()))
t = raw.decode("utf-8")
assert t.count("\r\n") == 0, "CRLF present"
lines = t.split("\n")

OLD = "(reinterpret_cast<uint64_t>(a.o0)&63u)"
NEW = "(reinterpret_cast<uint64_t>(a.o0)&31u)"
hits = [i for i, l in enumerate(lines, 1) if OLD in l]
print("occurrences of OLD: %d at lines %s" % (len(hits), hits))
for i in hits:
    print("  L%d: %s" % (i, lines[i-1].rstrip()[:180]))
assert len(hits) == 1, "must be exactly one occurrence"
i = hits[0]
lines[i-1] = lines[i-1].replace(OLD, NEW)
print("\nNEW L%d: %s" % (i, lines[i-1].rstrip()[:180]))
out = "\n".join(lines)
assert out.count("\r\n") == 0
assert not [c for c in out if ord(c) < 0x20 and c not in "\n\t"]
io.open(P, "w", encoding="utf-8", newline="\n").write(out)
nb = io.open(P, "rb").read()
print("\nnew bytes=%d (%+d) md5=%s lines=%d" % (len(nb), len(nb)-len(raw), hashlib.md5(nb).hexdigest(), out.count("\n")+1))
