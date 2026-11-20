import io
def find(lines, needle, start=0):
    for n in range(start, len(lines)):
        if needle in lines[n]: return n
    raise AssertionError(needle)
S = io.open("ops/radius/v117-vec-suffix/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
c0 = find(S, "// ======== [v110] Tier A")
c1 = find(S, "inline void RadiusRunRange")
print("chunk 范围:", c0+1, "..", c1, " 行数:", c1-c0)
print("--- chunk 头 4 行 ---")
for l in S[c0:c0+4]: print("   ", l[:120])
print("--- chunk 尾 4 行 ---")
for l in S[c1-4:c1]: print("   ", l[:120])
bal = 0; mn = 0
for l in S[c0:c1]:
    bal += l.count("{") - l.count("}")
    mn = min(mn, bal)
print("chunk 大括号净差额:", bal, " 过程中最小累计:", mn)
print("--- 前后文：c0 前 3 行 ---")
for l in S[max(0,c0-3):c0]: print("   ", l[:120])
print("--- v113 里 namespace AscendC 的位置 ---")
for n, l in enumerate(S, 1):
    if "namespace" in l: print(f"{n}: {l[:100]}")
