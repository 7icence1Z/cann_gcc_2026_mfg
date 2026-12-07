import hashlib, os
base = r"ops/radius/v2136-c2-thin-unlock"
new  = r"ops/radius/v2161-c4-vecfold"
for f in ("op_host/radius.cpp", "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h",
          "op_kernel/radius.cpp"):
    a = hashlib.md5(open(os.path.join(base, f), "rb").read()).hexdigest()
    b = hashlib.md5(open(os.path.join(new,  f), "rb").read()).hexdigest()
    sa = os.path.getsize(os.path.join(base, f)); sb = os.path.getsize(os.path.join(new, f))
    print("%-30s 父=%s(%7d)  本=%s(%7d)  %s" % (f, a[:12], sa, b[:12], sb, "同" if a == b else "改"))
print()
# 逐行 diff 统计
import difflib
ka = open(os.path.join(base, "op_kernel/radius.cpp"), encoding="utf-8").read().split("\n")
kb = open(os.path.join(new,  "op_kernel/radius.cpp"), encoding="utf-8").read().split("\n")
d = list(difflib.unified_diff(ka, kb, lineterm="", n=0))
add = [l for l in d if l.startswith("+") and not l.startswith("+++")]
dele = [l for l in d if l.startswith("-") and not l.startswith("---")]
print("kernel 行数：父 %d → 本 %d ；纯增 %d 行 / 纯删 %d 行" % (len(ka), len(kb), len(add), len(dele)))
print("删除的行（应只有 Duplicate/Cast/Adds 那几处以 if(!vfN) 包裹的原句）：")
for l in dele[:30]:
    print("   " + l[:120])
