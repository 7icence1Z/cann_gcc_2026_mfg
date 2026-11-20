import io, os, shutil
from pathlib import Path
src, dst = Path("ops/radius/v133-vecsync"), Path("ops/radius/v136-vecnogate")
if dst.exists(): shutil.rmtree(dst)
shutil.copytree(src, dst)
k = dst / "op_kernel" / "radius.cpp"
L = io.open(k, encoding="utf-8").read().splitlines()
hit = [n for n, l in enumerate(L) if "gg.GetValue" in l]
assert len(hit) == 1, hit
h = hit[0]
ind = L[h][:len(L[h]) - len(L[h].lstrip())]
L[h] = ind + "// [v136] \u8bca\u65ad\uff1a\u5f3a\u5236\u5173\u6389\u5757\u7ea7\u95e8\u63a7\uff08\u4e0d\u4fe1\u4efb WholeReduceMax \u591a repeat \u7684\u843d\u70b9\uff09\uff0c\u53ea\u7559\u9010\u5143\u7d20\u5224\u636e"
L.insert(h + 1, ind + "if (false) { continue; }")
io.open(k, "w", encoding="utf-8", newline="\n").write("\n".join(L) + "\n")
print("v136 kernel", os.path.getsize(k))
print("L%d: %s" % (h + 1, L[h].strip()[:90]), "| L%d: %s" % (h + 2, L[h + 1].strip()))
n = dst / "NOTES.md"
t = io.open(n, encoding="utf-8").read().replace("# v133-vecsync", "# v136-vecnogate")
t += """

## [v136] \u5206\u8fa8\u8bca\u65ad\u75b4\uff08\u4e0d\u662f\u4ea4\u4ed8\u54c1\uff09

v133 = v117b + WAR \u540c\u6b65 + \u7cbe\u786e\u590d\u6838\u3002\u82e5 v133 \u4ecd WA\u3001\u9519\u5143\u7d20\u4ecd \u2248 213\uff0c\u5219\u7528\u672c\u5305\u4e00\u67aa\u5206\u8fa8\uff1a
\u628a 64 \u70b9\u5757\u7ea7\u95e8\u63a7\uff08`gg.GetValue(rb*8)`\uff09\u5f3a\u5236\u5173\u6389\uff0c\u53ea\u7559\u6bcf\u4e2a\u8f66\u9053\u7684 `tt>0` \u5224\u636e\u3002

- **\u82e5\u672c\u5305\u53d8 Pass** \u21d2 \u6839\u56e0\u662f **`WholeReduceMax` \u591a repeat \u7684 dst \u8de8\u8dcc\u5355\u4f4d**\uff08`dstRepStride=1` \u4e0d\u7b49\u4e8e\u6bcf 64 \u70b9\u4e00\u4e2a float\uff09\uff1b
  \u672c\u4ed3\u552f\u4e00\u5b9e\u8bc1 `linalg_pinv.cpp:70` \u53ea\u505a\u8fc7 `repeatTimes=1`\uff0c\u6240\u4ee5\u8fd9\u6761\u672c\u6765\u5c31\u662f\u672a\u9a8c\u8bc1\u7684\u5047\u8bbe\u3002
- **\u82e5\u4ecd \u2248 213** \u21d2 \u95ee\u9898\u786e\u5b9a\u5728\u89e3\u4ea4\u9519\u6570\u636e\u672c\u8eab\uff08`Gather` count \u7684 32 B \u843d\u5730\u3001\u6216 `DataCopy` \u7684 `nf8` \u5411\u4e0a\u53d6\u6574\u8d8a\u754c\uff09\uff0c
  \u4e0b\u4e00\u6b65\u628a\u6574\u5217\u9a7b\u7559\u6539\u6210\u6bcf\u67e5\u8be2\u91cd\u65b0 `DataCopy` \u5e76\u53ea\u5904\u7406 `valid` \u843d\u5730\u7684\u90a3\u4e00\u70b9\u3002

\u4ee3\u4ef7\uff1a\u6bcf\u4e2a\u547d\u4e2d\u5757\u90fd\u8981\u626b 64 \u4e2a\u8f66\u9053\uff0c\u7a0d\u6162\uff08\u9884\u671f 32\u201340 \u00b5s\uff09\uff0c\u4f46\u8bed\u4e49\u4e0e v133 \u7b49\u4ef7\u3002
"""
io.open(n, "w", encoding="utf-8", newline="\n").write(t)
print("notes ok")
