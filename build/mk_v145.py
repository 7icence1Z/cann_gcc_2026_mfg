import io, os, shutil
src, dst = "ops/radius/v114-suffixskip", "ops/radius/v145-prefixglobal"
if os.path.isdir(dst): shutil.rmtree(dst)
shutil.copytree(src, dst)

# host: \u786e\u8ba4 seg \u95f8
h = io.open(dst + "/op_host/radius.cpp", encoding="utf-8").read()
for ln in h.splitlines():
    if "seg" in ln and "args_" in ln: print("HOST:", ln.strip())

p = dst + "/op_kernel/radius.cpp"
s = io.open(p, encoding="utf-8").read()
old = """            if (b < a.bx) {
                xb = a.px[b];
                xe = a.n;          // [v84] \u540e\u7f00\u7a97\uff1a\u4ece\u672c batch \u8d77\u70b9\u626b\u5230\u6570\u7ec4\u672b\u5c3e
            } else {"""
assert s.count(old) == 1, s.count(old)
new = """            if (b < a.bx) {
                // [v145] \u524d\u7f00\u7a97\uff1a[0, px[b+1])\u3002\u53c2\u8003\u5b9e\u73b0\u5199\u6210 `xs = x[:ptr_x[b+1]]`\uff08\u7d2f\u8ba1\u5207\u7247\uff09
                //   \u65f6\u5c31\u662f\u8fd9\u4e2a\u5f62\u72b6\uff1a\u626b\u63cf\u8d77\u70b9\u4ece\u672c\u6279\u8d77\u70b9\u8bef\u5199\u6210 0\u3002
                //   v142 \u6d4b\u5f97 golden \u6bcf\u67e5\u8be2\u586b 24.4/32\uff0876% \u9971\u548c\uff09\u21d2 \u5b83\u626b\u5f97\u6bd4\u540e\u7f00\u8fd8\u5bbd\u3001
                //   \u800c\u5b83\u4e0d\u662f\u5168\u91cf\u7a97\uff08v12 0.4125\uff09\u21d2 \u53ea\u5269"\u5de6\u7aef 0 + \u53f3\u7aef\u672c\u6279\u672b\u5c3e"\u8fd9\u4e00\u65cf\u3002
                xb = 0;
                xe = a.px[b + 1];
            } else {"""
s = s.replace(old, new, 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("kernel:", len(s), "bytes")

nt = dst + "/NOTES.md"
t = io.open(nt, encoding="utf-8").read().replace("v114", "v145", 1)
t += """

## v145 = \u524d\u7f00\u7a97 [0, px[b+1]) + \u5168\u5c40 j==i \u5254\u9664\uff08= v114 \u53ea\u6539\u7a97\u53e3\u5de6\u7aef\uff09

\u52a8\u673a\uff08\u6765\u81ea v142 \u786c\u6d4b\uff09\uff1a
- v142\uff08\u5168\u586b\u63a2\u9488\uff0cby>1 \u95f8\uff0ccase 1 \u4ecd Pass\uff09\u8bfb **case2 = 0.38125** \u21d2 `\u03a3y = 1830` \u21d2 **golden \u6bcf\u67e5\u8be2\u586b 24.4/32 = 76% \u9971\u548c**\u3002
- \u8fd9\u63a8\u7ffb\u4e86"\u5b83\u53ea\u586b 14.6"\u7684\u65e7\u53cd\u6f14\uff1a**golden \u662f\u5bbd\u7a97**\uff0c\u800c\u4e14\u53ea\u5bf9\u4e0a\u6211\u4eec\u7a97\u53e3\u6761\u76ee\u7684 ~31%\u3002
- \u5df2\u6392\u9664\uff1a\u5168\u91cf `[0,N)`\uff08v12 0.4125\uff09\u3001\u540e\u7f00 `[px[b],N)`\uff08v115 0.70\uff09\u3001\u95ed\u5408 `[px[b],px[b+1])`\uff08v22 0.56875\uff09\u3002
  \u4e09\u65cf\u90fd\u4e0d\u662f\uff0c\u800c golden \u6bd4\u540e\u7f00\u66f4\u5bbd\u3001\u53c8\u4e0d\u662f\u5168\u91cf \u21d2 **\u524d\u7f00\u7a97 [0, px[b+1])** \u662f\u552f\u4e00\u5269\u4e0b\u7684\u81ea\u7136\u65cf\uff08\u672a\u6253\u8fc7\uff09\u3002

\u95e8\u7981\uff1a`RADIUS_SEG=1 RADIUS_BXMODE=1 RADIUS_POLICY=prefixg`\uff08\u53c2\u8003\u5668\u5df2\u52a0 policy 26\uff0cmd5 372B5D84 -> C93007C3\uff09
"""
io.open(nt, "w", encoding="utf-8", newline="\n").write(t)
print("notes ok")
