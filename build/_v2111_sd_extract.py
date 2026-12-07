import re, hashlib, difflib, os
def extract(path, marker):
    t = open(path, encoding="utf-8").read()
    i = t.index(marker)
    j = t.index("{", i)
    d = 0
    k = j
    while True:
        if t[k] == "{": d += 1
        elif t[k] == "}":
            d -= 1
            if d == 0: break
        k += 1
    return t[i:k+1]
a = extract("ops/radius/v2110-combo-us4-c6-runmerge/op_kernel/radius.cpp", "__aicore__ inline bool RadiusSmallDirect(")
b = extract("ops/radius/v2024-c2direct-clean/op_kernel/radius.cpp", "__aicore__ inline bool RadiusSmallDirect(")
print("v2110 SmallDirect lines", a.count(chr(10))+1, "md5", hashlib.md5(a.encode()).hexdigest()[:12])
print("v2024 SmallDirect lines", b.count(chr(10))+1, "md5", hashlib.md5(b.encode()).hexdigest()[:12])
os.makedirs("build/v2111_work", exist_ok=True)
open("build/v2111_work/sd_2110.txt", "w", encoding="utf-8", newline=chr(10)).write(a)
open("build/v2111_work/sd_2024.txt", "w", encoding="utf-8", newline=chr(10)).write(b)
al = a.split(chr(10)); bl = b.split(chr(10))
sm = difflib.SequenceMatcher(None, al, bl)
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag != "equal":
        print(tag, "v2110", i1+1, i2, "v2024", j1+1, j2)
