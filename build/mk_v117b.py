import io, os, shutil
from pathlib import Path

base = Path("ops/radius/v84-suffixwin")
src  = Path("ops/radius/v117-vec-suffix")
dst  = Path("ops/radius/v117b-vec-suffix")
if dst.exists(): shutil.rmtree(dst)
shutil.copytree(base, dst)

L84  = io.open(base/"op_kernel"/"radius.cpp", encoding="utf-8").read().splitlines(True)
L117 = io.open(src /"op_kernel"/"radius.cpp", encoding="utf-8").read().splitlines(True)

def find(lines, needle, start=0):
    for n in range(start, len(lines)):
        if needle in lines[n]: return n
    raise AssertionError("没找到: " + needle)

c0 = find(L117, "// ======== [v110] Tier A")
c1 = find(L117, "inline void RadiusRunRange")
chunk = L117[c0:c1]
# 去掉末尾悬空的 template 头（它是 v113 里 RadiusRunRange 的，不随块走）
while chunk and chunk[-1].strip().startswith("template") :
    chunk.pop()
while chunk and chunk[-1].strip() == "":
    chunk.pop()
assert chunk[-1].rstrip().endswith("}"), chunk[-1]
# 大括号配平自检
bal = sum(l.count("{") - l.count("}") for l in chunk)
assert bal == 0, bal

# 插到 v84 的「模板头」之前（不是签名之前）
i0 = find(L84, "inline void RadiusRunRange(const RadiusCoreArgs &a) {")
j0 = i0
while j0 > 0 and (L84[j0-1].strip().startswith("template") or L84[j0-1].strip() == ""):
    j0 -= 1
    if L84[j0].strip().startswith("template"): break
assert L84[j0].strip().startswith("template"), L84[j0]
out = L84[:j0] + chunk + ["\n"] + L84[j0:]

# 分派插到 RadiusRunRange 的 { 之后
i1 = find(out, "inline void RadiusRunRange(const RadiusCoreArgs &a) {")
disp = [
"    // [v117b] Tier A 分派：fp32 且 n 可整列驻留 UB 才走向量路径；其余走 v84 标量兜底（语义同一套）。\n",
"    if (!FP16 && a.n >= 256 && a.n <= VEC_NMAX) {\n",
"        RadiusFillRange(a.o0, a.q0 * a.k, a.q1 * a.k);\n",
"        RadiusFillRange(a.o1, a.q0 * a.k, a.q1 * a.k);\n",
"        RadiusVecRun<DD>(a);\n",
"        return;\n",
"    }\n",
]
out = out[:i1+1] + disp + out[i1+1:]
t = "".join(out)
io.open(dst/"op_kernel"/"radius.cpp", "w", encoding="utf-8", newline="\n").write(t)
print("v117b kernel bytes:", os.path.getsize(dst/"op_kernel"/"radius.cpp"), " 向量块行数:", len(chunk))
bal2 = t.count("{") - t.count("}")
print("全文大括号净差额:", bal2)
