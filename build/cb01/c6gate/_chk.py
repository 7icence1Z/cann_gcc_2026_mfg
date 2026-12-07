import io, re
p = r"ops/radius/v1430-c6gate/op_kernel/radius.cpp"
src = io.open(p, encoding="utf-8", newline="").read()
lines = src.split("\n")
print("lines:", len(lines), "CRLF:", src.count("\r\n"))
for i in (1300, 1329, 1353, 1389, 1392, 1451, 1468, 1466):
    print(i, repr(lines[i-1][:100]))
# brace-depth scan from function start to see which block each rowOK use sits in
start = next(i for i,l in enumerate(lines) if "inline bool RadiusGridScan" in l)
print("func start line", start+1)
