import pathlib

p70 = pathlib.Path("ops/radius/v1770-splitkey/op_kernel/radius.cpp").read_text(encoding="utf-8")
p71 = pathlib.Path("ops/radius/v1771-d2-pairreduce/op_kernel/radius.cpp").read_text(encoding="utf-8")

m1 = "template <int DD, bool FP16>\n__aicore__ inline bool RadiusGridScan("
m2 = "// ===== [v809]"
i70_a = p70.index(m1)
i70_b = p70.index(m2)
i71_a = p71.index("inline void PairReduceSum(")
i71_a = p71.rindex("#if defined(FPGATE_LAND)", 0, i71_a)
i71_b = p71.index(m2)

merged = p70[:i70_a] + p71[i71_a:i71_b] + p70[i70_b:]
assert "\r" not in merged, "CRLF detected"
out = pathlib.Path("ops/radius/v1772-split-pairreduce/op_kernel/radius.cpp")
out.write_bytes(merged.encode("utf-8"))
print("OK merged bytes:", len(merged.encode("utf-8")), "lines:", merged.count("\n"))
