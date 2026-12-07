import io, sys
sys.stdout.reconfigure(encoding="utf-8")
lines = io.open(r"ops/radius/v1430-c6gate/op_kernel/radius.cpp", encoding="utf-8").read().split("\n")
for i in range(953, 1170):
    t = lines[i].strip()
    if t.startswith("return") or "return " in t and "//" not in t[:t.find("return")]:
        print("%4d %s" % (i + 1, lines[i]))
print("---- chunk loop head ----")
for i in range(1158, 1172):
    print("%4d %s" % (i + 1, lines[i]))
