import io, sys
sys.stdout.reconfigure(encoding="utf-8")
lines = io.open(r"ops/radius/v1430-c6gate/op_kernel/radius.cpp", encoding="utf-8").read().split("\n")
for i in range(953, 1000):
    print("%4d %s" % (i + 1, lines[i]))
