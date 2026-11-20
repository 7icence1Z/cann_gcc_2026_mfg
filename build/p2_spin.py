import io
P = "ops/radius/v170-hostwin/op_host/radius.cpp"
s = io.open(P, encoding="utf-8").read()
for l in s.splitlines():
    if "RADIUS_PROBE_SPIN_US" in l or "RADIUS_CPU_PROBE" in l:
        print("  现有:", l.strip())
import re
m = re.search(r"#define\s+RADIUS_PROBE_SPIN_US\s+(\d+)", s)
assert m, "找不到 SPIN 宏"
print("  SPIN 原值 =", m.group(1))
s = s.replace(m.group(0), "#define RADIUS_PROBE_SPIN_US 500")
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("  已改为 500 µs")
