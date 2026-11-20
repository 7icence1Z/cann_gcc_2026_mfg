import io, os, shutil
from pathlib import Path
src, dst = Path("ops/radius/v84-suffixwin"), Path("ops/radius/v122-top8probe")
if dst.exists(): shutil.rmtree(dst)
shutil.copytree(src, dst)
k = dst / "op_kernel" / "radius.cpp"
t = io.open(k, encoding="utf-8").read()
n = 0
for d in ("0", "1", "2", "3"):
    old = "if (cnt == k) { goto radius_done; }"
    break
# 收集上限 8（4 处 goto + 1 处 break）
c = t.count("if (cnt == k) { goto radius_done; }")
assert c == 4, c
t = t.replace("if (cnt == k) { goto radius_done; }", "if (cnt == 8) { goto radius_done; }")
assert t.count("if (cnt == k) { break; }") == 1
t = t.replace("if (cnt == k) { break; }", "if (cnt == 8) { break; }")
assert t.count("if (r2 > 0.0f) {") == 1
t = t.replace("if (r2 > 0.0f) {", "if (r2 > 0.0f) {   // [v122] \u63a2\u9488\uff1a\u4e0a\u9650 8")
old = """    for (int64_t c = cnt; c < k; ++c) {
        o0[slot + c] = -1;
        o1[slot + c] = -1;
    }"""
assert t.count(old) == 1
t = t.replace(old, """    for (int64_t c = cnt; c < k; ++c) {
        o0[slot + c] = i;    // [v122] \u63a2\u9488\uff1a\u6240\u6709\u69fd\u4f4d row0 \u5199 i
        o1[slot + c] = -2;   // [v122] \u63a2\u9488\uff1a\u672a\u547d\u4e2d\u69fd\u4f4d\u5199 -2
    }""", 1)
io.open(k, "w", encoding="utf-8", newline="\n").write(t)
print("v122 bytes:", os.path.getsize(k))
