import hashlib, difflib
def extract(path, marker="__aicore__ inline bool RadiusSmallDirect("):
    t = open(path, encoding="utf-8").read()
    i = t.index(marker)
    j = t.index("{", i)
    d = 0; k = j
    while True:
        if t[k] == "{": d += 1
        elif t[k] == "}":
            d -= 1
            if d == 0: break
        k += 1
    return t[i:k+1].split(chr(10))
a = extract("ops/radius/v2019-c2logn-us4clean/op_kernel/radius.cpp")
b = extract("ops/radius/v2022-c2direct/op_kernel/radius.cpp")
print("v2019 lines", len(a), "v2022 lines", len(b))
sm = difflib.SequenceMatcher(None, a, b)
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag != "equal":
        print("=== ", tag, "v2019", i1+1, i2, "v2022", j1+1, j2)
        for x in a[max(0,i1-2):i2]:
            print("   -", x)
        for x in b[max(0,j1-2):j2]:
            print("   +", x)
