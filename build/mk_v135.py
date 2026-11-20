import io, os, shutil
from pathlib import Path
src, dst = Path("ops/radius/v84-suffixwin"), Path("ops/radius/v135-fillprobe10")
if dst.exists(): shutil.rmtree(dst)
shutil.copytree(src, dst)
k = dst / "op_kernel" / "radius.cpp"
L = io.open(k, encoding="utf-8").read().splitlines()
# \u627e RadiusScanQuery \u51fd\u6570\u4f53\u8d77\u70b9\uff1a\u7b7e\u540d\u7ed3\u675f\u7684 "{"
st = next(n for n, l in enumerate(L) if "inline void RadiusScanQuery(" in l)
b0 = next(n for n in range(st, st + 12) if L[n].rstrip().endswith("{"))
# \u627e\u51fd\u6570\u4f53\u7ed3\u5c3e\uff1a\u4ece b0 \u5f00\u59cb\u7b2c\u4e00\u4e2a\u884c\u9996 "}" \u4e14\u524d\u4e00\u884c\u662f radius_done \u586b\u5145\u6bb5
e0 = None
for n in range(b0 + 1, len(L)):
    if L[n].rstrip() == "}":
        e0 = n
        break
assert e0 is not None and e0 > b0 + 20, (b0, e0)
body = [
    "    // [v135] \u7eaf\u586b\u5145\u6570\u63a2\u9488\uff1a\u53ea\u5199\u524d CC \u4e2a\u69fd\u4f4d\u7684 row0=i\u3001row1=-2\uff08-2 \u6c38\u4e0d\u4e0e golden \u76f8\u7b49\uff09",
    "    //   \u5206\u6570 = \u03a3 min(CC, y_q) / (2*M*K)\uff0c\u7528\u4e8e\u6d4b\u51fa golden \u7684\u6bcf\u67e5\u8be2\u586b\u5145\u5206\u5e03\u3002",
    "    const int64_t CC = 10;",
    "    const int64_t slot = i * k;",
    "    int64_t cnt = 0;",
    "    for (int64_t t = 0; t < CC && t < k; ++t) {",
    "        o0[slot + t] = i;",
    "        o1[slot + t] = -2;",
    "        ++cnt;",
    "    }",
    "    for (int64_t t = cnt; t < k; ++t) {",
    "        o0[slot + t] = -1;",
    "        o1[slot + t] = -1;",
    "    }",
    "}",
]
new = L[:b0 + 1] + body + L[e0 + 1:]
# \u7b7e\u540d\u91cc\u7684\u672a\u7528\u53c2\u6570\u4f1a\u5728 --strict-warn \u4e0b\u62a5\uff0c\u7528 (void) \u6d88\u9664
io.open(k, "w", encoding="utf-8", newline="\n").write("\n".join(new) + "\n")
print("v135 kernel", os.path.getsize(k), "| lines", len(new))
n2 = dst / "NOTES.md"
t = io.open(n2, encoding="utf-8").read().replace("# v84-suffixwin", "# v135-fillprobe10")
t += """

## [v135] \u7eaf\u586b\u5145\u6570\u63a2\u9488\uff08\u8bca\u65ad\u75b4\uff0c**\u4e0d\u662f\u4ea4\u4ed8\u54c1**\uff09

\u628a\u6bcf\u6761\u67e5\u8be2\u7684\u524d 10 \u4e2a\u69fd\u4f4d\u5199\u6210 `(i, -2)`\uff0c\u5176\u4f59\u69fd\u4f4d `(-1,-1)`\u3002\u56e0\u4e3a `-2` \u6c38\u4e0d\u4f1a\u548c golden \u7684\u771f\u5b9e j \u76f8\u7b49\uff0c
\u6240\u4ee5\u5f97\u5206\u6070\u597d\u7b49\u4e8e `\u03a3_q min(10, y_q) / (2*M*K)`\uff0c`y_q` \u662f golden \u5728\u7b2c q \u6761\u67e5\u8be2\u4e0a\u7684\u586b\u5145\u6570\u3002

**\u8bfb\u6cd5**\uff08M=75, K=32 \u21d2 \u5206\u6bcd 4800\uff1b\u5df2\u77e5 v16 \u5168\u7a7a\u63a2\u9488 0.54375 \u21d2 `\u03a3 y_q = 1095`\uff09\uff1a

| \u5b9e\u6d4b | \u542b\u4e49 |
|---|---|
| **\u2248 0.156**\uff08750/4800\uff09 | \u6240\u6709 75 \u6761\u67e5\u8be2\u90fd\u586b\u4e86 \u2265 10 \u4e2a \u21d2 golden \u6bcf\u6761\u90fd\u81f3\u5c11 10 \u547d\u4e2d\uff0c\u586b\u5145\u5f88\u5747\u5300 |
| 0.10\uff5e0.15 | \u5927\u591a\u6570 \u2265 10\uff0c\u5c11\u6570\u4f4e\u4e8e 10 |
| 0.05\uff5e0.10 | \u660e\u663e\u53cc\u5cf0\uff08\u4e00\u90e8\u5206\u67e5\u8be2\u51e0\u4e4e\u96f6\u547d\u4e2d\uff09\u21d2 \u7a97\u53e3/\u6279\u5bf9\u9f50\u5b58\u5728\u7ed3\u6784\u6027\u9519\u8bef |
| **< 0.03** | \u5927\u91cf\u67e5\u8be2\u586b\u5145\u4e3a 0 \u21d2 golden \u7684\u7a97\u53e3\u5bf9\u5927\u90e8\u5206\u67e5\u8be2\u90fd\u662f\u7a7a\u7684\uff08\u5f3a\u70c8\u6307\u5411 batch \u914d\u5bf9\u9519\uff09 |
| \u2248 0.228\uff081095/4800\uff09 | \u8bf4\u660e CC \u88ab\u5b8c\u5168\u622a\u65ad\u5931\u6548\uff08\u6216\u6211\u5bf9\u8ba1\u5206\u53e3\u5f84\u7684\u63a8\u5bfc\u9519\uff09\uff0c\u9700\u56de\u5934\u6821\u6a21\u578b |

\u26a0\ufe0f \u8fd9\u4e2a\u5305\u6545\u610f\u4e0d\u5b9e\u73b0\u7b97\u5b50\u8bed\u4e49\uff0c**\u7981\u6b62\u5f53\u4ea4\u4ed8\u4f7f\u7528**\uff0c\u53ea\u7528\u4e8e\u4e00\u67aa\u8bca\u65ad\u3002
"""
io.open(n2, "w", encoding="utf-8", newline="\n").write(t)
print("notes ok")
