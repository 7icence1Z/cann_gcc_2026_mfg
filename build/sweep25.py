import io, re
t = io.open("ops/radius/v84-suffixwin/op_kernel/radius.cpp", encoding="utf-8").read()
m = re.search(r"struct RadiusCoreArgs \{(.*?)\n\};", t, re.S)
print("=== v84 RadiusCoreArgs ===")
print(m.group(0)[:900] if m else "没找到")
print()
need = ["q0","q1","px","py","bx","by","n","seg","ignSame","o0","o1","x","y","r2","k","m"]
body = m.group(0) if m else ""
print("缺失字段:", [f for f in need if not re.search(r"\b%s\b" % f, body)])
print("是否有 RadiusFillRange:", "RadiusFillRange" in t)
print("v84 内核行数:", len(t.splitlines()))
