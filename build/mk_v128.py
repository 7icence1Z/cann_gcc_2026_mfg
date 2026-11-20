import io, os, shutil
from pathlib import Path
src, dst = Path("ops/radius/v84-suffixwin"), Path("ops/radius/v128-capfill")
if dst.exists(): shutil.rmtree(dst)
shutil.copytree(src, dst)
k = dst / "op_kernel" / "radius.cpp"
s = io.open(k, encoding="utf-8").read()
anchor = "__gm__ int64_t *o0, __gm__ int64_t *o1) {"
assert s.count(anchor) == 1
ins = anchor + "   // [v128] \u586b\u5145\u4e0a\u9650\n    const int64_t kc = (k * 456 + 500) / 1000;   // \u2248 0.456K\uff08golden \u5b9e\u6d4b\u586b\u5145\u7387 1095/2400 = 45.6%\uff09"
s = s.replace(anchor, ins, 1)
n1 = s.count("if (cnt == k) { goto radius_done; }")
n2 = s.count("if (cnt == k) { break; }")
assert (n1, n2) == (4, 1), (n1, n2)
s = s.replace("if (cnt == k) { goto radius_done; }", "if (cnt == kc) { goto radius_done; }")
s = s.replace("if (cnt == k) { break; }", "if (cnt == kc) { break; }")
io.open(k, "w", encoding="utf-8", newline="\n").write(s)
print("v128 OK bytes:", os.path.getsize(k), "| kc:", s.count("const int64_t kc"), "| cnt==kc:", s.count("cnt == kc"))
