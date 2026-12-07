import io, sys
sys.stdout.reconfigure(encoding="utf-8")
a = io.open(r"ops/radius/v1390-rowwide/op_kernel/radius.cpp", encoding="utf-8", newline="").read().split("\n")
b = io.open(r"ops/radius/v1430-c6gate/op_kernel/radius.cpp", encoding="utf-8", newline="").read().split("\n")
print("v1390 lines", len(a), " v1430 lines", len(b))
assert len(a) == len(b)
for i,(x,y) in enumerate(zip(a,b)):
    if x != y:
        print("L%d"%(i+1))
        print("  -", x)
        print("  +", y)
print("--- segGate uses in v1430 ---")
for i,l in enumerate(b):
    if "segGate" in l:
        print("L%d"%(i+1), l[:130])
