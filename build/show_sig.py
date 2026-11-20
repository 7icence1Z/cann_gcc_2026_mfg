import io
L = io.open("ops/radius/v191-localj/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
for i in range(114, 128):
    print("%4d|%s" % (i+1, L[i]))
