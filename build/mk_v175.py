import io, os, re, shutil, sys
SRC, DST = "ops/radius/v115-suffixlocal", "ops/radius/v175-spinprobe"
if os.path.isdir(DST): shutil.rmtree(DST)
shutil.copytree(SRC, DST)
P = os.path.join(DST, "op_host", "radius.cpp")
s = io.open(P, encoding="utf-8").read()

spin = (
    "// [v175] 计时边界探针：tiling 内纯 host 自旋，不依赖任何头文件。\n"
    "static void RadiusProbeSpinHost() {\n"
    "    volatile unsigned long a = 1UL;\n"
    "    for (unsigned long i = 0UL; i < 500000UL; ++i) {\n"
    "        a = a * 1664525UL + 1013904223UL;\n"
    "    }\n"
    "    (void)a;\n"
    "}\n\n"
)
m = re.search(r"static\s+ge::graphStatus\s+TilingFunc\s*\(\s*gert::TilingContext\s*\*\s*\w+\s*\)\s*\{", s)
assert m, "找不到 TilingFunc 定义"
s = s[:m.start()] + spin + s[m.start():]
m2 = re.search(r"static\s+ge::graphStatus\s+TilingFunc\s*\(\s*gert::TilingContext\s*\*\s*\w+\s*\)\s*\{", s)
ins = m2.end()
s = s[:ins] + "\n    RadiusProbeSpinHost();" + s[ins:]
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("v175: 已在 TilingFunc 首行插入自旋探针（500k 次 LCG，无头文件依赖）")
print("TilingFunc 片段:")
for l in s.splitlines():
    if "RadiusProbeSpinHost" in l or "TilingFunc(" in l:
        print("   ", l.strip())
