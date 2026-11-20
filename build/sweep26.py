import io
# v84: 找 RadiusRunRange 定义与 y 批循环起点
t84 = io.open("ops/radius/v84-suffixwin/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
print("=== v84 关键锚点 ===")
for n, l in enumerate(t84, 1):
    if "RadiusRunRange" in l or "for (int64_t b = 0" in l or "RadiusScanQuery" in l or "RadiusCoreArgs a" in l or "constexpr" in l:
        print(f"{n}: {l[:130]}")
print()
t117 = io.open("ops/radius/v117-vec-suffix/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
print("=== v117(当前, 基于v113) 向量块锚点 ===")
for n, l in enumerate(t117, 1):
    if ("Tier A" in l or "RadiusFillRange" in l or "RadiusVecRun" in l or "void RadiusRunRange" in l
        or "int64_t bb = 0" in l or "[v117]" in l or "VEC_NMAX" in l or "if (!FP16" in l):
        print(f"{n}: {l[:130]}")
