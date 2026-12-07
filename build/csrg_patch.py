# -*- coding: utf-8 -*-
import io, os, shutil, hashlib
SRC = r"ops\radius\v2335-us4-fma"
DST = r"ops\radius\v2382-csrg"
if os.path.exists(DST):
    print("EXISTS, abort"); raise SystemExit(1)
shutil.copytree(SRC, DST)
P = os.path.join(DST, "op_kernel", "radius.cpp")
raw = io.open(P, "rb").read()
print("orig %d B md5 %s" % (len(raw), hashlib.md5(raw).hexdigest()))
t = raw.decode("utf-8")
assert t.count("\r\n") == 0
L = t.split("\n")
OLD = "            if (f16s && kk > 0 && n > 0) {"
NEW = "            if (kk > 0 && n > 0) {             // [v2382] 去掉 f16s 限定：L4288 的诊断对 c4/c5 同样成立"
hits = [i for i, l in enumerate(L, 1) if l == OLD]
print("exact-line hits:", hits)
assert hits == [4295], hits
L[4294] = NEW
t2 = "\n".join(L)
assert t2.count("\r\n") == 0
bad = [c for c in t2 if ord(c) < 0x20 and c not in "\n\t"]
assert not bad, bad
io.open(P, "w", encoding="utf-8", newline="\n").write(t2)
nb = io.open(P, "rb").read()
print("new %d B (%+d) md5 %s lines %d" % (len(nb), len(nb)-len(raw), hashlib.md5(nb).hexdigest(), t2.count("\n")+1))
print("\n--- context L4292-4307 ---")
L2 = t2.split("\n")
for i in range(4292, 4308):
    print("%5d | %s" % (i, L2[i-1].rstrip()[:170]))
