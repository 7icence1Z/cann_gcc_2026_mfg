import io,sys
sys.stdout.reconfigure(encoding="utf-8")
k=io.open("ops/radius/v2154-us4-turbo/op_kernel/radius.cpp",encoding="utf-8").read().split("\n")
for i in range(2722,2762): print(i+1, k[i].rstrip()[:150])
