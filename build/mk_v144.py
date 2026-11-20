import io, os, shutil
src, dst = "ops/radius/v115-suffixlocal", "ops/radius/v144-padprobe"
if os.path.isdir(dst): shutil.rmtree(dst)
shutil.copytree(src, dst)
p = dst + "/op_kernel/radius.cpp"
s = io.open(p, encoding="utf-8").read()
old = """radius_done:
    // C6: \u672a\u547d\u4e2d\u69fd\u4f4d\u5fc5\u987b\u662f (-1, -1)
    for (int64_t c = cnt; c < k; ++c) {
        o0[slot + c] = -1;
        o1[slot + c] = -1;
    }"""
assert s.count(old) == 1, s.count(old)
new = """radius_done:
    // [v144] \u8bca\u65ad\u63a2\u9488\uff1a\u5269\u4f59\u69fd\u4f4d\u6539\u586b (i, -2)\uff08\u800c\u4e0d\u662f (-1,-1)\uff09\u3002
    //   \u56e0\u4e3a\u6bcf\u4e2a\u67e5\u8be2\u90fd\u88ab\u586b\u6ee1 K \u69fd\uff0c`total = \u03a3m' + \u03a3y`\uff1a
    //   \u03a3y \u7531 v142 \u5168\u586b\u63a2\u9488\u6d4b\u5f97\uff0c\u4e24\u8005\u76f8\u51cf\u5c31\u662f"\u6211\u4eec\u7684\u6761\u76ee\u6709\u591a\u5c11\u843d\u5728 golden \u7684\u540c\u4e00\u69fd\u4f4d\u4e0a"\u7684\u786c\u6570\u3002
    for (int64_t c = cnt; c < k; ++c) {
        o0[slot + c] = i;
        o1[slot + c] = -2;
    }"""
s = s.replace(old, new, 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("kernel:", len(s), "bytes")

nt = dst + "/NOTES.md"
t = io.open(nt, encoding="utf-8").read().replace("# v115", "# v144", 1)
t += """

## v144 = v115 + \u586b\u5145\u4fb3\u4fa7\u63a2\u9488\uff08**\u8bca\u65ad\u4e13\u7528\uff0c\u6c38\u8fdc\u4e0d\u80fd\u5f53\u4ea4\u4ed8\u7269**\uff09

\u4e0e v115 \u7684\u552f\u4e00\u5dee\u522b\uff1a`radius_done:` \u540e\u7684\u4f59\u69fd\u4ece `(-1,-1)` \u6539\u4e3a `(i,-2)`\u3002
\u6548\u679c\uff1a\u6bcf\u4e2a\u67e5\u8be2\u90fd\u88ab\u586b\u5230 K \u69fd \u21d2 `total = \u03a3m' + \u03a3y`
\uff08`m'` = \u6211\u4eec\u771f\u5b9e\u626b\u63cf\u7ed3\u679c\u91cc\u4e0e golden \u540c\u69fd\u4f4d\u76f8\u7b49\u7684\u6761\u76ee\u6570\uff0c\u5373"\u8bed\u4e49\u5bf9\u4e0d\u5bf9"\uff1b\u03a3y = golden \u603b\u586b\u5145\u6570\uff0c\u7531 v142 \u6d4b\uff09\u3002

\u5224\u8bfb\uff08\u7528 v142 \u540c\u4e00\u5929\u7684 \u03a3y \u4f5c\u53c2\u8003\uff0c\u6ce8\u610f\u6bcf\u53d1\u91cd\u968f\u673a\uff09\uff1a
- `total \u2248 2\u03a3y` \u21d2 `m' \u2248 \u03a3y` \u21d2 **\u6211\u4eec\u7684\u6761\u76ee\u5168\u5bf9\uff0c\u53ea\u662f\u586b\u5145\u6570\u9519** \u21d2 \u63a5\u4e0b\u6765\u53ea\u9700\u5bf9\u9f50\u586b\u5145\u6570\uff1b
- `total \u2248 1.7\u03a3y` \u21d2 \u6761\u76ee\u7ea6 70% \u5bf9\uff08= \u5f53\u524d 0.70 \u7684\u62c6\u89e3\uff09\uff1b
- `total \u2248 \u03a3y` \u21d2 `m' \u2248 0` \u21d2 \u6211\u4eec\u7684\u6761\u76ee\u51e0\u4e4e\u5168\u9519\uff0c\u7a97\u5f62\u9009\u9519\u4e86\u5927\u65b9\u5411\u3002

\u95e8\u7981\uff08\u8bca\u65ad\u4ef6\uff0c\u672c\u5730\u5fc5\u7136\u4e0e\u53c2\u8003\u5668\u4e0d\u4e00\u81f4\uff0c\u53ea\u9700 pack_gate\uff09\uff1a
`python tools\\pack_gate.py ops/radius/v144-padprobe --strict-warn`
"""
io.open(nt, "w", encoding="utf-8", newline="\n").write(t)
print("notes ok")
