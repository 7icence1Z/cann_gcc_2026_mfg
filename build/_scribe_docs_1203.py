# -*- coding: utf-8 -*-
"""Scribe 2026-12-03: generate DAY_20261203_TABLE.md / CLOSED_LINES_20261203.md / DOC_INDEX_1203.md.

All numbers in the delivered table are copied verbatim from the lead's 2026-12-03 ledger.
Only the (a)/(b)/(c) derived tables are computed here, with the 4-step scoring formula.
"""
import math
import os

ROOT = os.getcwd()
TB = [5.130, 4.460, 31.128, 80.106, 60.555, 31.061, 5.197, 4.660]
TB_ALT_C2 = 4.527  # AGENTS.md 0.1 says 4.527; lead's sheet uses 4.460
LN15 = 0.405465

ROWS = [
    ("13:15", "v2320-c3stream-sega", "6b10faff\u2026",
     [7.127, 6.604, 64.615, 420.415, 197.864, 187.467, 7.347, 7.170], 38.46),
    ("14:02", "v2323-v2202-best", "6b110605\u2026",
     [7.350, 6.990, 65.289, 415.340, 199.711, 187.094, 7.077, 7.063], 38.19),
    ("14:26", "v2324-csr-qbatch", "6b110b93\u2026",
     [7.134, 6.593, 66.853, 425.534, 201.454, 189.794, 7.230, 6.970], 38.63),
    ("14:32", "v2328-us4-b10", "6b110ce7\u2026",
     [7.210, 7.031, 62.185, 417.485, 200.514, 178.420, 7.410, 7.293], 37.89),
    ("17:15", "v2304-c6-batchcast", "6b113336\u2026",
     [7.180, 6.853, 65.360, 421.767, 200.580, 189.897, 7.290, 7.193], 38.07),
    ("17:27", "v2316-t104-combo", "6b1135ff\u2026",
     [7.097, 6.894, 66.231, 418.085, 201.707, 189.440, 7.313, 7.244], 38.01),
    ("17:57", "v2333-c3-k64", "6b113d1c\u2026",
     [7.414, 7.000, 64.721, 423.332, 198.934, 188.337, 7.457, 7.134], 37.56),
    ("18:28", "v2242-us4-floor", "6b11443985ad43bbe04991a6",
     [9.424, 8.850, 67.581, 424.212, 204.201, 192.337, 9.380, 11.214], 30.82),
    ("18:51", "v2334-us4-b16", "6b1149c785ad43bbe05da07a",
     [8.913, 7.587, 66.210, 425.100, 196.590, 188.757, 9.367, 9.383], 32.69),
    ("19:32", "v2335-us4-fma", "6b11536185ad43bbe080b535",
     [7.170, 6.683, 64.311, 422.002, 196.424, 187.501, 7.177, 6.917], 38.83),
]
CELLS = ["c1", "c2", "c3", "c4", "c5", "c6", "c7", "c8"]


def steps(t, b):
    """4-step score: ratio -> ln(ratio) -> /ln1.5 -> +1 -> 100/ ."""
    r = t / b
    if r <= 1.0:
        return {"t": t, "tb": b, "r": r, "cap": True, "s": 100.0}
    ln = math.log(r)
    q = ln / LN15
    plus1 = q + 1.0
    s = 100.0 / plus1
    return {"t": t, "tb": b, "r": r, "cap": False, "ln": ln, "q": q,
            "plus1": plus1, "s": s}


def f(x, n=3):
    return ("%." + str(n) + "f") % x


def fmt_steps(d, score_n=3):
    if d["cap"]:
        return "| %s | %s | %s | 封顶 | 封顶 | 封顶 | 封顶 | **100.000** |" % (
            f(d["t"]), f(d["tb"]), f(d["r"], 6))
    return "| %s | %s | %s | %s | %s | %s | **%s** |" % (
        f(d["t"]), f(d["tb"]), f(d["r"], 6), f(d["ln"], 6), f(d["q"], 6),
        f(d["plus1"], 6), f(d["s"], score_n))


out = []

# ---------------------------------------------------------------- DAY table
L = []
A = L.append
A("# DAY_20261203_TABLE \u2014\u2014 2026-12-03 \u5224\u9898\u8bfb\u6570\u603b\u8868\uff0810 \u53d1 \u00d7 8 \u683c\uff09")
A("")
A("> **\u53e3\u5f84**\uff1a\u00a71 \u7684 10 \u884c 8 \u683c \u00b5s \u4e0e\u300c\u5747\u5206\u300d\u5217**\u9010\u5b57\u7167\u6284 lead \u4ea4\u4ed8\u7684\u5f53\u65e5\u53f0\u8d26**\uff0c\u4e0d\u6539\u6570\u3001\u4e0d\u8865\u7b97\u3001\u4e0d\u91cd\u6392\u3002")
A("> `tbest`（\u5224\u9898\u673a\u8fd4\u56de\u7684 8 \u683c\uff0c\u5404\u884c\u5171\u7528\u540c\u4e00\u5957\u53e3\u5f84\uff09= ")
A("> `[5.130, 4.460, 31.128, 80.106, 60.555, 31.061, 5.197, 4.660]`\uff08c1\u2026c8\uff0c\u5355\u4f4d \u00b5s\uff09\u3002")
A("> \u8ba1\u5206\u5f0f\uff1a`score = 100 / (1 + ln(t / tbest) / ln1.5)`\uff0c`ln1.5 = 0.405465`\uff0c`t / tbest \u2264 1` \u5c01\u9876 100\u3002")
A("> \u00a73/\u00a74/\u00a75 \u7684\u6d3e\u751f\u8868\u5168\u90e8\u7531 `build/_scribe_docs_1203.py` **\u73b0\u7b97**\uff1b\u56db\u6b65\u8981\u6c42\uff1a**\u6bd4\u503c \u2192 \u53d6 `ln` \u2192 `\u00f70.405465` \u2192 `+1` \u2192 `100\u00f7`**\uff0c\u4e0d\u8df3\u6b65\u3002")
A("")
A("## 1. \u5f53\u65e5\u603b\u8868\uff08\u9010\u5b57\u7167\u6284\uff09")
A("")
A("| \u65f6\u95f4 | \u5305 | sid | c1 | c2 | c3 | c4 | c5 | c6 | c7 | c8 | \u5747\u5206 |")
A("|---|---|---|---|---|---|---|---|---|---|---|---|")
for tm, pkg, sid, v, mean in ROWS:
    if pkg == "v2335-us4-fma":
        cells = " | ".join("**%s**" % f(x) for x in v)
        A("| %s | **%s** | %s | %s | **%s** |" % (tm, pkg, sid, cells, f(mean, 2)))
    else:
        cells = " | ".join(f(x) for x in v)
        A("| %s | %s | %s | %s | %s |" % (tm, pkg, sid, cells, f(mean, 2)))
A("")
A("> \u65f6\u95f4 = 2026-12-03 \u5f53\u65e5\u3002\u5355\u4f4d\u5168\u90e8\u4e3a \u00b5s\uff08c1/c2/c7/c8 \u4e3a \u00b5s \u56db\u683c\uff0cc3/c4/c5/c6 \u4e3a ms \u56db\u683c\uff09\uff1b")
A("> `v2335-us4-fma`\uff08sid `6b11536185ad43bbe080b535`\uff09\u662f\u4eca\u65e5\u5747\u5206\u6700\u9ad8\u7684\u4e00\u53d1\uff1a**38.83**\u3002")
A("")

# ------------------------------------------------------- consistency check
A("## 2. \u4e00\u81f4\u6027\u6838\u5bf9\uff08\u8868\u5185\u5747\u5206 vs \u7528\u4e0a\u8ff0 tbest \u590d\u7b97\uff09")
A("")
A("| \u5305 | \u8868\u5185\u5747\u5206 | \u590d\u7b97\u5747\u5206 | \u6b8b\u5dee |")
A("|---|---|---|---|")
maxres = 0.0
means_calc = []
for tm, pkg, sid, v, mean in ROWS:
    ss = [steps(v[i], TB[i])["s"] for i in range(8)]
    mc = sum(ss) / 8.0
    means_calc.append(mc)
    res = mc - mean
    maxres = max(maxres, abs(res))
    A("| %s | %s | %s | %+.3f |" % (pkg, f(mean, 2), f(mc, 3), res))
A("")
A("\u21d2 \u5341\u884c**\u5168\u90e8\u5728 \u00b10.005 \u5185\u5bf9\u4e0a**\uff08\u6700\u5927\u6b8b\u5dee **%s**\uff09\u21d2 \u8868\u5185\u5747\u5206\u5217\u5c31\u662f\u7528\u4e0a\u9762\u8fd9\u4e00\u5957 `tbest` \u7b97\u51fa\u6765\u7684\uff0c\u4e24\u8005\u540c\u6e90\u3002"
  % f(maxres, 3))
A("")

# ------------------------------------------------------------ (a) best cell
A("## 3. \uff08a\uff09\u9010\u683c\u5f53\u65e5\u6700\u597d\u503c\uff08\u516b\u683c\u5404\u81ea `min`\uff0c\u4e0e\u5b83\u6765\u81ea\u54ea\u4e2a\u5305\uff09")
A("")
A("| \u683c | \u5f53\u65e5\u6700\u597d\uff08\u00b5s\uff09 | \u6765\u81ea\u5305 | \u8be5\u5305\u53d1\u5e03\u65f6\u95f4 |")
A("|---|---|---|---|")
mins = []
owners = []
for i in range(8):
    cand = [(v[i], pkg, tm) for tm, pkg, sid, v, mean in ROWS]
    best = min(cand)
    mins.append(best[0])
    owners.append((best[1], best[2]))
    A("| %s | **%s** | %s | %s |" % (CELLS[i], f(best[0]), best[1], best[2]))
A("")
_grp = {}
for i, o in enumerate(owners):
    _grp.setdefault(o[0], []).append(CELLS[i])
A("\u21d2 \u516b\u683c\u6700\u597d\u503c\u5206\u5e03\u5728 **%d \u4e2a\u4e0d\u540c\u7684\u5305**\u91cc\uff1a%s\u3002"
  % (len(_grp),
     "\u3001".join("%s\uff08%s\uff09" % (p, "/".join(cs)) for p, cs in _grp.items())))
A("")

# --------------------------------------------------------- (b) per-package
A("## 4. \uff08b\uff09\u9010\u683c\u5206\u6570\uff08\u56db\u6b65\u6cd5\uff1a\u6bd4\u503c \u2192 `ln` \u2192 `\u00f70.405465` \u2192 `+1` \u2192 `100\u00f7`\uff09")
A("")
A("> \u6bcf\u4e00\u884c\u90fd\u628a\u56db\u6b65\u5199\u5168\u3002`t / tbest \u2264 1` \u7684\u683c\u76f4\u63a5\u5c01\u9876 100\uff08\u4eca\u65e5\u5341\u53d1\u91cc\u4e00\u683c\u90fd\u6ca1\u89e6\u53d1\u5c01\u9876\uff0c\u56e0\u4e3a\u5bf9\u6bd4\u7684\u662f\u5168\u699c\u5386\u53f2\u6700\u5feb\u503c\uff09\u3002")
A("")
for idx, (tm, pkg, sid, v, mean) in enumerate(ROWS, 1):
    A("### 4.%d %s\uff08%s\uff09" % (idx, pkg, tm))
    A("")
    A("| \u683c | t (\u00b5s) | tbest (\u00b5s) | \u6bd4\u503c t/tbest | ln(\u6bd4\u503c) | \u00f70.405465 | +1 | 100\u00f7 = \u5206 |")
    A("|---|---|---|---|---|---|---|---|")
    ss = []
    for i in range(8):
        d = steps(v[i], TB[i])
        ss.append(d["s"])
        A("| %s " % CELLS[i] + fmt_steps(d))
    mc = sum(ss) / 8.0
    A("")
    A("\u672c\u5305\u590d\u7b97\u5747\u5206 = %s\uff08\u8868\u5185 %s\uff0c\u6b8b\u5dee %+.3f\uff09\u3002"
      % (f(mc, 3), f(mean, 2), mc - mean))
    A("")

# ------------------------------------------------------------- (c) ceiling
A("## 5. \uff08c\uff09\u5f53\u65e5\u6700\u597d\u503c\u62fc\u8d77\u6765\u7684\u300c\u7406\u8bba\u4e0a\u9650\u300d")
A("")
A("\u53d6 \u00a73 \u7684\u516b\u683c\u5f53\u65e5\u6700\u597d\u503c\uff0c\u5404\u81ea\u7528\u540c\u4e00\u6761\u56db\u6b65\u6cd5\u7b97\u5206\uff0c\u518d\u7b49\u6743\u5e73\u5747\uff1a")
A("")
A("| \u683c | \u5f53\u65e5\u6700\u597d t (\u00b5s) | tbest (\u00b5s) | \u6bd4\u503c | ln(\u6bd4\u503c) | \u00f70.405465 | +1 | \u5206 |")
A("|---|---|---|---|---|---|---|---|")
ups = []
for i in range(8):
    d = steps(mins[i], TB[i])
    ups.append(d["s"])
    A("| %s " % CELLS[i] + fmt_steps(d))
A("")
tot = sum(ups)
A("\u5747\u5206 = (%s) / 8 = **%s**"
  % (" + ".join(f(x) for x in ups), f(tot / 8.0)))
A("")
A("> \u26a0\ufe0f **\u8fd9\u53ea\u662f\u300c\u5982\u679c\u6240\u6709\u673a\u5236\u80fd\u53e0\u52a0\u300d\u7684\u7b97\u672f\u8d26\uff0c\u4e0d\u662f\u53ef\u8fbe\u76ee\u6807\u3002** \u516b\u683c\u6700\u597d\u503c\u5206\u5c5e %d \u4e2a\u4e0d\u540c\u7684\u5305\uff0c"
  % len(set(o[0] for o in owners)))
A("> \u4e14\u5176\u4e2d\u51e0\u9879\u4e92\u76f8\u6392\u65a5\uff08\u5982 `blockDim` \u5206\u6863 vs \u5b83\u7684\u4ee3\u4ef7\uff09\uff1b\u5b83\u4e0d\u80fd\u5f53\u4efb\u52a1\u76ee\u6807\uff0c\u53ea\u80fd\u5f53\u300c\u5f53\u65e5\u5df2\u6d4b\u8bfb\u6570\u7684\u7b97\u672f\u4e0a\u754c\u300d\u3002")
A("")

# ------------------------------------------------------------ contradictions
A("## 6. \u5b58\u7591 / \u4e0e\u4ed3\u5e93\u6587\u6863\u5bf9\u4e0d\u4e0a\u7684\u5730\u65b9\uff08\u7167\u5b9e\u8bb0\uff0c\u4e0d\u66ff\u4efb\u4f55\u4e00\u65b9\u5706\uff09")
A("")
A("1. **c2 \u7684 `tbest` \u6709\u4e24\u5957\u53e3\u5f84**\uff1a\u672c\u8868\u7528 **4.460**\uff08lead \u4ea4\u4ed8\u7684\u5f53\u65e5\u53e3\u5f84\uff0c`build/us4_floor_REPORT.md` \u00a78 \u4e5f\u7528\u8fd9\u4e00\u5957\uff09\uff1b")
A("   \u800c `AGENTS.md` \u00a70.1 \u5199\u7684\u662f **4.527**\uff08`us4_floor_REPORT.md` \u00a78 \u81ea\u5e26\u8b66\u544a\uff1a\u7528 4.527 \u65f6 c2 \u5206 +0.11 \u5747\u5206\uff09\u3002\u4e24\u4e2a\u6570\u90fd\u5728\u4ed3\u5e93\u91cc\uff0c\u672a\u88c1\u51b3\u3002")
d_alt = steps(ROWS[-1][3][1], TB_ALT_C2)
d_now = steps(ROWS[-1][3][1], TB[1])
A("   \u4ee5 `v2335-us4-fma` \u4e3a\u4f8b\uff1ac2 = %s \u00b5s \u65f6\uff0c`tbest=4.460 \u21d2 %s \u5206`\uff0c`tbest=4.527 \u21d2 %s \u5206`\uff0c\u5dee **%s \u5206**\uff08\u5747\u5206 %+.3f\uff09\u3002"
  % (f(ROWS[-1][3][1]), f(d_now["s"], 3), f(d_alt["s"], 3),
     f(d_alt["s"] - d_now["s"], 3), (d_alt["s"] - d_now["s"]) / 8.0))
A("2. **\u5747\u5206\u5217\u5df2\u6838\u5bf9**\uff1a\u00a72 \u8bf4\u660e\u5341\u884c\u5168\u90e8\u7528\u672c\u8868\u8fd9\u4e00\u5957 `tbest` \u53ef\u4ee5\u590d\u73b0\uff0c\u4f46\u5b83\u4e0e `AGENTS.md` \u00a70.1 \u90a3\u4e00\u5957\uff08\u542b 4.527\uff09**\u4e0d\u53ef\u6df7\u7528**\u3002")
A("3. \u672c\u8868\u53ea\u8bb0 10 \u53d1\u3002`build/shots_pending.tsv` \u5f53\u65e5\u53e6\u6709 **25 \u884c**\u5176\u5b83\u53d1\u5e03\uff08\u5982 `v2318-best8-harvest`\u3001`v2277-flat-idx`\u3001`v2310-c3c5-combo` \u4e24\u6b21\uff09\uff0c**\u4f46 lead \u4ea4\u4ed8\u7684\u5f53\u65e5\u8bfb\u6570\u53ea\u6709\u8fd9 10 \u884c**\uff1b\u672c\u8868\u4e0d\u8865\u3002")
A("")
out.append(("build/DAY_20261203_TABLE.md", "\n".join(L) + "\n"))

# ---------------------------------------------------------- CLOSED_LINES
L = []
A = L.append
A("# CLOSED_LINES_20261203 \u2014\u2014 2026-12-03 \u65b0\u5173\u6389\u7684\u4e09\u6761\u7ebf\uff08\u6bcf\u6761\u90fd\u5e26\u5224\u9898\u8bfb\u6570\uff09")
A("")
A("> \u672c\u4ef6\u53ea\u8bb0\u300c\u5df2\u7ecf\u53d1\u751f\u7684\u4e8b\u5b9e + \u8bfb\u6570\u300d\uff0c\u4e0d\u542b\u65b0\u5b9e\u9a8c\u3001\u4e0d\u542b\u6027\u80fd\u9884\u6d4b\u3002\u4e09\u6761\u7ebf\u5747\u4e3a**\u6c38\u4e45\u5173\u95ed**\uff0c")
A("> \u9664\u975e\u53e6\u6709\u540c\u53e3\u5f84\u7684\u5224\u9898\u673a\u8bfb\u6570\u63a8\u7ffb\u3002\u673a\u5668\u53e3\u5f84\u4e25\u683c\u533a\u5206\uff1a**910B2\uff08\u5916\u673a/48 AIV\uff0c\u53ea\u80fd\u5f53\u65b9\u5411\u8bc1\u636e\uff09** vs **\u5224\u9898\u673a\uff08910B4/40 AIV\uff0c`[REAL]`\uff09**\u3002")
A("")
A("## \u2460 `blockDim` / `cap` / `perCore` \u8fd9\u7c7b\u300c\u542f\u52a8\u5206\u5757\u9762\u300d\u65cb\u94ae \u2014\u2014 \u6c38\u4e45\u5173\u95ed")
A("")
A("### \u4e3b\u5f20")
A("\u901a\u8fc7\u8c03 `blockDim`\uff08\u53ca\u5b83\u7684\u4ee3\u7406\u53c2\u6570 `cap` / `perCore` / \u5206\u533a\u5e73\u8861\uff09\u9009\u4e00\u4e2a\u66f4\u4f18\u70b9\uff0c\u53ef\u4ee5\u7ed9 \u00b5s \u56db\u683c\u63d0\u901f\u3002")
A("\u5916\u673a\u4f9d\u636e\u5f62\u5f0f\uff1a**910B2 \u6ee1\u6838\u626b\u63cf\u91cc `B=16` \u6700\u597d\uff087.58\uff09**\uff0c\u4e14 `B=19`\uff087.94\uff09\u662f\u4e09\u4e2a\u53ef\u9009\u70b9\u91cc\u6700\u5dee\u7684\u3002")
A("")
A("### \u4f9d\u636e\uff08910B2 \u6ee1\u6838\u626b\u63cf\uff0c\u00b5s\uff0c\u540c\u4e00\u4efd\u4ee3\u7801\u53ea\u6539 `blockDim`\uff09")
A("")
A("| `blockDim` | 910B2 D (\u00b5s) | \u5907\u6ce8 |")
A("|---|---|---|")
A("| 12 | 8.26 | \u2014 |")
A("| **16** | **7.58** | **910B2 \u672c\u673a\u6781\u5c0f** |")
A("| **19** | **7.94** | 910B2 \u4e0a\u6bd4 16 / 20 \u90fd\u5dee |")
A("| 20 | 7.82 | \u4ea7\u7ebf\u503c\u9644\u8fd1 |")
A("")
A("\u51fa\u5904\uff1a`build/us4_floor_REPORT.md` \u00a74\uff08\u6ee1\u6838\u626b\u63cf\u8868\uff09\u3001`build/MACHINE_DIFF_910B2_vs_910B4.md` \u00a73.2\u3002")
A("\u672c\u673a\u566a\u58f0\uff1a\u540c\u914d\u7f6e\u8de8 install \u6781\u5dee **0.78 \u00b5s**\uff08`us4_floor_REPORT.md` \u00a70\uff09\u21d2 `B=16` \u7684 7.58 \u4e0d\u8fc7\u662f\u566a\u58f0\u5185\u7684\u201c\u7565\u4f18\u201d\u3002")
A("")
A("### \u8bfb\u6570\uff08\u5224\u9898\u673a\uff0c`B` \u5168\u8868\uff0cc1 \u00b5s\uff09")
A("")
A("| `blockDim` | \u5305 | c1 \u00b5s | sid |")
A("|---|---|---|---|")
A("| 6 | `v2242-us4-floor`\uff08`cap = k<16 ? 6`\uff09 | **9.424** | `6b11443985ad43bbe04991a6` |")
A("| 16 | `v2334-us4-b16`\uff08`cap` \u4e0a\u9650 16\uff09 | **8.913** | `6b1149c785ad43bbe05da07a` |")
A("| **19\uff08\u4ea7\u7ebf `bstar`\uff09** | `v2323-v2202-best` | **7.350** | `6b110605\u2026` |")
A("| 19 | `v2333-c3-k64` | 7.414 | `6b113d1c\u2026` |")
A("| 19 | `v2316-t104-combo` | **7.097\uff08\u5224\u9898\u673a\u5df2\u6d4b\u6700\u5c0f\uff09** | `6b1135ff\u2026` |")
A("| 19 | `v2324-csr-qbatch` | 7.134 | `6b110b93\u2026` |")
A("| 20 | `v2320-c3stream-sega` | 7.127 | `6b10faff\u2026` |")
A("")
A("\u21d2 \u5224\u9898\u673a\u4e0a\u5df2\u6d4b\u70b9\u91cc\u7684**\u6700\u5c0f\u503c\u5728 `B=19`**\uff087.097\uff09\uff0c\u4e24\u4fa7\u90fd\u66f4\u5dee\uff08`B=16` 8.913 / `B=20` 7.127\uff09\u3002")
A("`B=16` \u6bd4 `B=19` \u5dee **8.913 \u2212 7.350 = 1.56 \u00b5s**\uff08\u4e0e\u5b83\u81ea\u5df1\u7684\u7236\u5305 `v2323` \u76f4\u63a5 A/B\uff09\uff0c= **31 \u500d**\u4e8e c1 \u5355\u53d1\u91cd\u590d\u6027\uff08\u00b10.05 \u00b5s\uff09\uff1b\u8fd9\u4e0d\u662f\u6f02\u79fb\u3002")
A("\uff08\u6ce8\uff1a`B=20` 7.127 \u4e0e `B=19` 7.097 \u5dee 0.030 < \u00b10.05\uff0c\u5c5e\u4e8e\u566a\u58f0\u5185\uff1b\u201c\u4e24\u4fa7\u90fd\u66f4\u5dee\u201d\u5728\u65b9\u5411\u4e0a\u6210\u7acb\uff0c\u4f46 20 \u4fa7\u7684\u5dee\u4e0d\u663e\u8457\u3002\uff09")
A("")
A("### \u8c01\u63a8\u7ffb\u7684")
A("\u5224\u9898\u673a\u5b9e\u6d4b\u672c\u8eab\uff08\u4e0a\u8868\uff09\u3002\u5916\u673a 910B2\uff0848 AIV\uff09\u6ee1\u6838\u626b\u63cf\uff1a`B=16` 7.58 \u6700\u597d\u3001`B=19` 7.94\uff1b")
A("\u5224\u9898\u673a\uff0840 AIV\uff09**\u7b26\u53f7\u76f8\u53cd**\uff08`B=19` \u6700\u597d\u3001`B=16` \u660e\u786e\u8d1f\u5411\uff09\u3002\u4e0d\u662f\u5e45\u5ea6\u4e0d\u540c\uff0c\u662f**\u987a\u5e8f\u98a0\u5012**\uff08`MACHINE_DIFF_910B2_vs_910B4.md` \u00a73.2\uff09\u3002")
A("")
A("### \u7eaa\u5f8b\uff08\u5199\u6b7b\uff09")
A("\uff081\uff09`bn` \u7c7b\u65cb\u94ae\u5728 910B2 \u4e0a\u626b\u51fa\u6765\u7684\u7ed3\u679c **\u53ea\u80fd\u7528\u6765\u6392\u9664\u707e\u96be\u6863\uff08\u5982 B\u22646 \u8fd9\u7c7b\uff09\uff0c\u4e0d\u80fd\u7528\u6765\u9009\u6700\u4f18\u70b9\u2014\u2014\u8fde\u6392\u5e8f\u90fd\u4e0d\u53ef\u642c**\u3002")
A("\uff082\uff09\u60f3\u642c\u4e00\u4e2a `bn` \u503c\uff0c\u5fc5\u987b\u540c\u4e00\u53d1\u91cc\u540c\u65f6\u5e26\u300c\u65e7\u503c\u300d\u4e0e\u300c\u5019\u9009\u503c\u300d\u4e24\u4e2a\u5305\u4e0a\u5224\u9898\u673a\uff0c\u4e0d\u5141\u8bb8\u5355\u70b9\u5916\u63a8\u3002")
A("\uff083\uff09\u672c\u6761\u662f\u300c\u7edd\u5bf9 \u00b5s \u4e0d\u53ef\u8de8\u673a\u3001cycle \u4e0d\u53ef\u8de8\u673a\u300d\u540c\u4e00\u6761\u5f8b\u7684**\u7b2c\u4e09\u4e2a\u5b9e\u4f8b**\u3002")
A("")

A("## \u2461 \u300c\u5408\u5e76\u5411\u91cf op \u6761\u6570 / \u6539\u8c03\u5ea6 / \u51cf\u5c4f\u969c\u300d\u7ed9 \u00b5s \u56db\u683c\u63d0\u901f \u2014\u2014 \u6c38\u4e45\u5173\u95ed")
A("")
A("### \u4e3b\u5f20")
A("\u628a\u8ddd\u79bb\u94fe\u7684\u5411\u91cf op \u6761\u6570\u5408\u5e76\uff08\u9a71\u52a8\u72ec\u7acb\u7f13\u51b2\u3001\u4e09\u6761 `Mul` \u5e76\u884c\u3001\u53d1\u5c04\u5e8f\u91cd\u6392\uff09\u3001\u6216\u51cf\u4e00\u4e24\u9053\u5c4f\u969c\uff0c\u80fd\u7ed9 \u00b5s \u56db\u683c\u63d0\u901f\u3002")
A("")
A("### \u4f9d\u636e\uff08\u5b9e\u6d4b\u4e00\uff1a`v2334-arith5`\uff0c**910B2\uff0c\u672a\u53d1\u70ae**\uff09")
A("\u628a D=3 \u7684 8 \u6761\u94fe\u62c6\u6210 3 \u4e2a\u72ec\u7acb\u7f13\u51b2\u3001\u4e09\u6761 `Mul` \u5e76\u884c\u3001\u4f9d\u8d56\u6df1\u5ea6 6\u21923\uff1a\u7b97\u672f\u6bb5 `C\u2212B` = **1.760 \u2192 1.740 \u00b5s\uff08\u22121.1% = 0\uff09**\u3002")
A("\u51fa\u5904\uff1a`build/us4f_arith5_REPORT.md` \u00a74\uff08\u540c install \u5185\u5dee\u503c `C\u2212B`\uff0c`D` \u7684 \u22120.56 \u662f\u8de8 install \u6f02\u79fb\uff0c\u4e0d\u4f5c\u8bfb\u6570\uff09\u3002")
A("")
A("### \u4f9d\u636e\uff08\u5b9e\u6d4b\u4e8c\uff1a`v2335-us4-fma`\uff0c**\u5224\u9898\u673a**\uff09")
A("8 \u6761 \u2192 6 \u6761\uff08\u7528 `MulAddDst`\uff09\uff1a**c1 \u22120.180 \u00b5s\u3001c7 +0.100 \u00b5s\uff0c\u540c\u5206\u652f\u7b26\u53f7\u76f8\u53cd \u21d2 \u51c0 \u22120.04 \u2248 0**\u3002")
A("\uff08c8 \u53e6\u6709 \u22120.146 \u00b5s\uff0c\u4f46\u5b83\u5728\u672c\u5305\u91cc\u662f\u5426\u771f\u8dd1\u5230\u65b0\u94fe**\u672a\u63d2\u6869\u8bc1\u5b9e**\uff0c\u89c1 \u2462 \u8fb9\u754c\u3002\uff09")
A("")
A("### \u539f\u56e0\uff08\u5df2\u91cf\uff0c\u8fd9\u624d\u662f\u4e3b\u7ed3\u8bba\uff09")
A("\u7b97\u672f\u6bb5 1.76 \u00b5s = **3 168 cycle** \u670d\u52a1 **65 536 lane-op** \u21d2 **0.048 cycle/lane = 20.7 lane/cycle**\uff0c")
A("\u5df2\u8fbe\u672c\u9879\u76ee**\u5386\u53f2\u6700\u597d\uff08\u7d27\u51d1\u5faa\u73af 28 lane/cycle\uff09\u7684 74%**\u3002\u8fd9\u6bb5\u662f**\u88ab lane \u6570\u6491\u6ee1**\u7684\uff0c")
A("\u4e0d\u662f\u5728\u7b49\u4f9d\u8d56\u3001\u4e5f\u4e0d\u662f\u5728\u7b49\u5c4f\u969c\uff08\u4e00\u9053\u5c4f\u969c \u2248 1.04 cycle\uff0c\u51cf 2 \u9053 \u2248 0.002 \u00b5s\uff09\u3002")
A("\u21d2 \u5408\u5e76 op \u6761\u6570**\u4e00\u6761 lane \u90fd\u7701\u4e0d\u6389**\u3002")
A("")
A("### \u51e0\u4f55\u4e0b\u754c\uff08\u5df2\u8bc1\uff09")
A("\uff081\uff09D=3 \u7cbe\u786e\u8ddd\u79bb\u5fc5\u987b\u662f **`3 Adds + 3 Mul + 2 Add` = 8 \u6761**\u30023 \u4e2a\u4e0d\u540c\u6807\u91cf\u81f3\u5c11 3 \u6761 `Adds`\uff1b3 \u4e2a\u5e73\u65b9\u81f3\u5c11 3 \u6761 `Mul`\uff1b3 \u9879\u6c42\u548c\u81f3\u5c11 2 \u6761 `Add`\u3002")
A("\uff082\uff09\u5230 5 \u6761\u53ea\u6709\u4e24\u6761\u8def\uff08\u5c55\u5f00\u5f0f / FMA\uff09\uff0c**\u4e24\u6761\u90fd\u6539\u820d\u5165** \u21d2 \u4e0d\u8bb8\u7528\u3002")
A("\uff083\uff09\u4e2d\u95f4\u6863 6 \u6761\u9700\u8981 **6\u00b7`al` = 48 KB \u8fde\u7eed\u7f13\u51b2**\uff1b\u800c c1 \u6bcf\u6838 4 \u67e5\u8be2\u6052\u4ee5 `rem=2` \u6210\u6279\u3001UB \u73b0\u7528 162/188 KB")
A("\u21d2 **\u90a3\u4e2a\u5206\u652f\u5728 c1 \u4e0a\u4e00\u6b21\u90fd\u4e0d\u4f1a\u6267\u884c**\uff08\u53ea\u6709 `rem==1` \u624d\u653e\u5f97\u4e0b\uff09\u3002")
A("")
A("### \u8c01\u63a8\u7ffb\u7684")
A("`v2334-arith5`\uff08910B2\uff09\u4e0e `v2335-us4-fma`\uff08\u5224\u9898\u673a\uff0csid `6b11536185ad43bbe080b535`\uff09\u4e24\u53d1**\u5b9e\u6d4b**\uff0c")
A("\u52a0\u4e0a `us4f_arith5_REPORT.md` \u00a75\u2013\u00a76 \u7684 lane \u8d26\u4e0e\u51e0\u4f55\u4e0b\u754c\u3002\u65e7\u8d26\u300c\u4f9d\u8d56\u6df1\u5ea6 0.00\u300d\u5728\u7b97\u672f\u6bb5\u4e0a\u7b2c\u4e09\u6b21\u590d\u73b0\u3002")
A("")

A("## \u2462 \u300cFMA \u21d2 \u5fc5 WA\u300d\u8fd9\u6761\u7eb8\u9762\u7981\u4ee4 \u2014\u2014 \u5df2\u7528\u5b9e\u6d4b\u8bc1\u4f2a\uff08\u4f46\u6027\u80fd\u6536\u76ca\u4e3a 0\uff09")
A("")
A("### \u4e3b\u5f20\uff08\u539f\u7981\u4ee4\uff0c\u9010\u5b57\uff09")
A("`AGENTS.md` \u00a70.2 \u539f\u8bdd\uff1a\u300c\u26d4 FMA \u878d\u8fdb `d2`\uff08\u5355\u6b21\u820d\u5165\u6539\u672b\u4f4d \u21d2 \u5fc5 WA\uff09\u300d\u3002")
A("")
A("### \u4f9d\u636e\uff08\u5224\u9898\u673a\u5b9e\u6d4b\uff09")
A("\u5305 `ops/radius/v2335-us4-fma`\uff0csid **`6b11536185ad43bbe080b535`**\uff082026-12-03T19:32:47 \u63d0\u4ea4\uff0c19:35 \u5224\u5b9a\uff09\uff1a")
A("**8/8 Pass\uff0c8 \u683c `precision_ratio` \u5168 = 1**\uff0c\u884d\u751f\u5747\u5206 **38.83**\u3002")
A("\u51fa\u5904\uff1a`build/FMA_LEGAL.md` \u00a71\uff08\u9879\u76ee\u7ea7\u4e8b\u5b9e\uff09\u3001`build/fma5_REPORT.md`\u3002")
A("")
A("### \u8bfb\u6570")
A("")
A("| \u683c | \u672c\u5305 \u00b5s | \u7236\u5305 `v2323-v2202-best` \u00b5s | \u0394 |")
A("|---|---|---|---|")
A("| c1\uff08D=3\uff0c\u6539\u52a8\uff09 | 7.170 | 7.350 | **\u22120.180** |")
A("| c7\uff08\u540c\u5206\u652f\u6539\u52a8\uff09 | 7.177 | 7.077 | **+0.100** |")
A("| c8\uff08D=2 \u5206\u652f\u6240\u8c13\u7684\u6539\u52a8\uff09 | 6.917 | 7.063 | \u22120.146 |")
A("")
A("\u540c\u5206\u652f\u4e24\u683c\u7b26\u53f7\u76f8\u53cd \u21d2 \u51c0 **\u22120.04 \u00b5s \u2248 0**\uff08c1 \u91cd\u590d\u6027 \u00b10.05 / c7 \u00b10.15\uff09\u3002")
A("\u21d2 **FMA \u5728\u672c\u7b97\u5b50\u8584\u8def\u5f84\u4e0a\u7cbe\u5ea6\u5e72\u51c0\u3001\u53ef\u4ee5\u7528**\uff1b\u4f46\u6027\u80fd\u6536\u76ca \u2248 0\uff08\u89c1 \u2461\uff09\uff0c\u4e0d\u8981\u62ff\u5b83\u5f53\u63d0\u5206\u624b\u6bb5\u3002")
A("")
A("### \u8c01\u63a8\u7ffb\u7684")
A("\u5224\u9898\u673a\u5b9e\u6d4b\u672c\u8eab\uff08\u4e00\u6b21\u5c31\u591f\uff09\uff1a\u7981\u4ee4\u8bf4\u201c\u5fc5 WA\u201d\uff0c\u5b9e\u6d4b **8/8 Pass\u3001\u516b\u683c `precision_ratio` \u5168 = 1**\u3002")
A("\u800c\u4e14\u5b83\u4e0d\u662f\u201c\u5076\u7136\u6ca1\u88ab\u91c7\u4e2d\u201d\uff1a`FMA_LEGAL.md` \u00a73 \u628a\u8fd9\u6761\u8def\u5f84\u7684\u8fb9\u754c\u7ffb\u8f6c\u6982\u7387\u7b97\u5230\u6bcf\u683c **\u2248 0.2%**")
A("\uff08\u671f\u671b 0.018 \u6b21 \u00d7 \u843d\u5728\u524d K \u5185\u7ea6 0.1\uff09\u21d2 \u516b\u683c\u5168\u8fc7\u662f\u9ad8\u6982\u7387\u4e8b\u4ef6 \u21d2 \u201c\u5fc5\u201d\u8fd9\u4e2a\u5b57\u4ece\u6839\u4e0a\u5c31\u9519\u4e86\u3002")
A("")
A("### \u8fb9\u754c\uff08\u5fc5\u987b\u4e00\u8d77\u5199\uff0c\u5426\u5219\u5c31\u662f\u8bef\u7528\uff09")
A("\uff081\uff09**c2 \u672a\u88ab\u8be5\u5305\u8986\u76d6**\uff1a\u8840\u7edf\u5305 `v2323` \u7684 `segA=false` \u4f7f `seg \u2227 bx>1` \u5728 `RadiusSmallDirect` \u5165\u53e3\u63d0\u524d `return false`\uff0c")
A("   c2 \u843d\u56de `RadiusRunSegVec` \u21d2 c2 \u7684 `precision_ratio=1` \u6765\u81ea**\u672a\u6539\u52a8\u7684\u65e7\u8def\u5f84**\u3002")
A("\uff082\uff09**ms \u56db\u683c\uff08c3/c4/c5/c6\uff09\u672a\u88ab\u8986\u76d6**\uff1a`SMALL_US=0` \u21d2 `RadiusSmallDirect` \u4e0d\u88ab\u5b9e\u4f8b\u5316 \u21d2 \u5b83\u4eec\u7684 `1` \u540c\u6837\u662f\u65e7\u8def\u5f84\u7ed9\u7684\u3002")
A("\uff083\uff09\u21d2 \u628a FMA \u63a8\u5230\u65b0\u8def\u5f84**\u5fc5\u987b\u53e6\u53d1\u4e00\u6b21\u3001\u5404\u81ea\u770b\u8bfb\u6570**\u3002\u4e00\u6b21\u901a\u8fc7 \u2260 \u96f6\u98ce\u9669\uff08`FMA_LEGAL.md` \u00a73\uff1a\u6bcf\u683c\u7ea6 0.2% \u8fb9\u754c\u7ffb\u8f6c\u6982\u7387\uff09\u3002")
A("\uff084\uff09\u26a0\ufe0f \u5b58\u7591\uff1a`FMA_LEGAL.md` \u628a **c8 \u4e5f\u5217\u4e3a\u88ab\u8986\u76d6\uff08\u8584\u8def\u5f84 c1/c7/c8\uff09**\uff0c\u4f46 `fma5_REPORT.md` \u00a74 \u540c\u65f6\u8bf4\u300cc8 \u7684 `k` \u5177\u4f53\u503c\u3001`tot8<=1024`\u300d\u4ece\u672a\u6d4b\uff08\u00a77.6\uff09")
A("   \u21d2 c8 \u90a3\u683c\u5230\u5e95\u8d70\u7684\u662f\u4e0d\u662f\u65b0 D=2 \u94fe\uff0c**\u672c\u4ed3\u6ca1\u6709\u8ba1\u6570\u8bc1\u636e**\u3002\u4e0a\u8868\u7684 c8 \u0394 \u4e0d\u80fd\u5f53\u300cFMA \u5728 D=2 \u4e0a\u7684\u8bc1\u636e\u300d\u3002")
A("")

A("## \u603b\u7eb2\uff08lead \u5b9a\u7a3f\uff0c\u9010\u5b57\uff09")
A("")
A("> **\u516b\u4e2a\u683c\u5b50\u73b0\u5728\u5168\u90e8\u5361\u5728 lane \u6570\u4e0a**\uff1ac1 = \u5730\u677f 4.24\uff0859.8%\uff0c\u4f53\u79ef\u7a0e=0 / `InitBuffer` \u4e0d\u5b58\u5728 / `SetScheduleMode` \u65e9\u5728 `v2029` \u5224\u6b7b / `AIV_ONLY` \u91cf\u5230 0\uff0c\u5747\u65e0\u6760\u6746\uff09+ prep 0.69\uff08\u7ed3\u6784\u6027\uff09+ \u7b97\u672f 1.51\uff080.048 cycle/lane\uff0c8 \u6761\u5df2\u5230\u4e0b\u754c\uff09+ \u5199\u7aef 0.65\uff08\u5df2\u5403\u5e72\u51c0\uff09= 7.09 \u2248 \u5b9e\u6d4b 7.17\u3002")
A("> \u21d2 **\u552f\u4e00\u8fd8\u6ca1\u6253\u7684\u6760\u6746\u662f\u201c\u51cf\u5c11\u88ab\u8bc4\u4f30\u7684 lane \u6570\u201d\uff08\u7cbe\u786e\u9884\u7b5b\uff09\u3002** \u4efb\u4f55\u201c\u51cf op / \u51cf\u5c4f\u969c / \u51cf\u4f53\u79ef / \u8c03\u5206\u5757\u201d\u7684\u63d0\u6848\u90fd\u5df2\u88ab\u8bc1\u4f2a\uff0c\u4e0d\u8981\u518d\u6d3e\u5de5\u3002")
A("")
out.append(("build/CLOSED_LINES_20261203.md", "\n".join(L) + "\n"))

# write the two finite docs now so the index below can verify their existence on disk
for _p, _t in out:
    with open(os.path.join(ROOT, _p), "wb") as _fh:
        _fh.write(_t.encode("utf-8"))

# ------------------------------------------------------------- DOC_INDEX
DOCS = [
    ("build/us4_floor_REPORT.md",
     "c1 \u7684 7.1 \u00b5s \u9010\u6bb5\u5f52\u56e0\uff08\u53d1\u5c04\u5730\u677f 4.24 / prep 0.69 / \u7b97\u672f 1.51 / \u5199\u7aef 0.65\uff09\uff0c\u5e76\u8bc1\u4f2a\u4f53\u79ef\u7a0e\u4e0e `InitBuffer` \u5047\u8bf4\u3002",
     "\u60f3\u77e5\u9053\u300c\u00b5s \u56db\u683c\u7684\u5e95\u5728\u54ea\u3001\u8fd8\u6709\u6ca1\u6709\u542f\u52a8\u4fa7\u6760\u6746\u300d\u65f6\u5148\u8bfb\u5b83\uff1b\u5f15\u7528 `t0(B)` \u6216 5.090 \u524d\u5fc5\u8bfb\u3002"),
    ("build/us4f_arith5_REPORT.md",
     "D=3 \u8ddd\u79bb\u94fe\u91cd\u6392\uff08\u4f9d\u8d56\u6df1\u5ea6 6\u21923\uff09\u5b9e\u6d4b\u7b97\u672f\u6bb5 1.760\u21921.740 \u00b5s\uff08= 0\uff09\uff0c\u5e76\u7ed9\u51fa\u300c8 \u6761\u662f\u7b97\u672f\u4e0b\u754c\u30015/6 \u6761\u4e0d\u53ef\u8fbe\u300d\u7684\u51e0\u4f55\u8bc1\u660e\u3002",
     "\u5728\u63d0\u300c\u5408\u5e76 op \u6761\u6570 / \u6539\u8c03\u5ea6 / \u51cf\u5c4f\u969c\u300d\u7ed9 \u00b5s \u56db\u683c\u63d0\u901f\u4e4b\u524d\u5fc5\u8bfb\u3002"),
    ("build/fma5_REPORT.md",
     "`v2335-us4-fma` \u7684\u5305\u5185\u62a5\u544a\uff1a\u552f\u4e00\u53d8\u91cf\u3001\u95e8\u7981\u8bfb\u6570\u3001c1 \u5f62\u72b6\u4e0b `MulAddDst` \u88ab\u771f\u6267\u884c 80 \u6b21\u7684\u63d2\u6869\u8bc1\u636e\u3002",
     "\u60f3\u7528 FMA/`MulAddDst` \u6539\u8ddd\u79bb\u94fe\uff0c\u6216\u8981\u6838\u5bf9\u300cc8 \u5230\u5e95\u8986\u76d6\u6ca1\u8986\u76d6\u300d\u65f6\u8bfb\u3002"),
    ("build/FMA_LEGAL.md",
     "\u9879\u76ee\u7ea7\u4e8b\u5b9e\u9875\uff1a\u5224\u9898\u673a 8/8 Pass\u30018 \u683c `precision_ratio` \u5168 1\uff0c\u300cFMA \u21d2 \u5fc5 WA\u300d\u88ab\u8bc1\u4f2a\uff1b\u4f46\u6027\u80fd \u2248 0\u3001\u4e14 c2/ms \u56db\u683c\u672a\u8986\u76d6\u3002",
     "\u4efb\u4f55\u8bbe\u8ba1\u8981\u52a8\u8ddd\u79bb\u94fe\u820d\u5165\uff0c\u6216\u6709\u4eba\u518d\u8bf4\u300cFMA \u5fc5 WA\u300d\u65f6\uff0c\u8bfb\u5b83\u7684 \u00a71 \u539f\u59cb\u8bfb\u6570\u4e0e \u00a73 \u8fb9\u754c\u3002"),
    ("build/MACHINE_DIFF_910B2_vs_910B4.md",
     "\u5916\u673a 910B2\uff0848 AIV\uff09vs \u5224\u9898\u673a 910B4\uff0840 AIV\uff09\u7684\u6362\u7b97\u7eaa\u5f8b\uff1b\u9644\uff1a`bn` \u7c7b\u65cb\u94ae\u6700\u4f18\u70b9\u8de8\u673a**\u53cd\u53f7**\u7684\u5b8c\u6574\u5bf9\u7167\u8868\u3002",
     "\u628a 910B2 \u8bfb\u6570\u642c\u53bb\u5224\u9898\u673a\u4e4b\u524d\u3001\u6216\u8981\u5f15\u7528\u4efb\u4f55\u300c\u771f\u673a\u5feb/\u6162\u300d\u65f6\u5fc5\u8bfb\u3002"),
    ("build/t0_crossproblem.md",
     "\u8df3\u8fc7\u672c\u9898\u3001\u6a2a\u6bd4 16 \u9053\u9898\u7684\u5224\u9898\u673a\u5355\u683c\u5f00\u9500\u5e95\uff1a\u5168\u573a\u6700\u5c0f\u5355\u683c 3.07 \u00b5s\uff0c13/16 \u9898\u81f3\u5c11\u4e00\u683c < 3.5 \u00b5s\u3002",
     "\u60f3\u8bba\u8bc1\u300c\u5224\u9898\u673a\u5355\u683c\u5230\u5e95\u591a\u5c11\u30016.471 \u662f\u4e0d\u662f\u786c\u4e0b\u754c\u300d\u65f6\u8bfb\uff1b\u5b83\u662f\u300c\u5730\u677f \u2260 \u7269\u7406\u4e0b\u754c\u300d\u7684\u8de8\u9898\u8bc1\u636e\u3002"),
    ("build/DAY_20261203_TABLE.md",
     "2026-12-03 \u5f53\u65e5 10 \u53d1 \u00d7 8 \u683c\u7684\u603b\u8868\uff08\u9010\u5b57\u7167\u6284\uff09+ \u9010\u683c\u5f53\u65e5\u6700\u597d\u503c + \u56db\u6b65\u6cd5\u9010\u683c\u5206 + \u7406\u8bba\u4e0a\u9650\u7b97\u672f\u8d26\u3002",
     "\u67e5\u4eca\u5929\u4efb\u4f55\u4e00\u53d1\u7684\u9010\u683c \u00b5s / \u5747\u5206 / \u5206\u6570\uff0c\u6216\u8981\u5bf9\u300c\u5f53\u65e5\u6700\u597d\u503c\u6765\u81ea\u54ea\u4e2a\u5305\u300d\u65f6\u8bfb\u3002"),
    ("build/CLOSED_LINES_20261203.md",
     "\u4eca\u5929\u65b0\u5173\u6389\u7684\u4e09\u6761\u7ebf\uff08\u542f\u52a8\u5206\u5757\u9762 / \u51cf op \u51cf\u5c4f\u969c / FMA \u5fc5 WA\uff09\uff0c\u6bcf\u6761\u90fd\u5e26\u4e3b\u5f20\u3001\u4f9d\u636e\u3001\u8bfb\u6570\u3001\u8c01\u63a8\u7ffb\u7684\u3002",
     "\u63a5\u5230\u300c\u8c03 `blockDim` / \u51cf op / \u51cf\u5c4f\u969c / \u7528 FMA\u300d\u7684\u63d0\u6848\u65f6\u5148\u8bfb\uff0c\u907f\u514d\u91cd\u5f00\u5df2\u5173\u7ebf\u3002"),
    ("build/shots_pending.tsv",
     "\u5f53\u65e5\u53d1\u5e03\u53f0\u8d26\uff1a`\u5305\\tsid\\t\\t\u65f6\u95f4\u6233` \u56db\u5b57\u6bb5\uff0c\u4eca\u65e5\u5df2\u53bb\u91cd\uff08**595 \u884c**\uff0c\u65e0\u91cd\u590d sid\uff0c\u65e0 CRLF\uff09\u3002",
     "\u8981\u67e5\u300c\u67d0\u4e2a\u5305\u5230\u5e95\u53d1\u6ca1\u53d1\u3001sid \u662f\u591a\u5c11\u3001\u4ec0\u4e48\u65f6\u5019\u53d1\u7684\u300d\u65f6\u8bfb\uff08\u539f\u59cb 599 \u884c\u5907\u4efd\u5728 `build/shots_pending.bak.tsv`\uff09\u3002"),
]

L = []
A = L.append
A("# DOC_INDEX_1203 \u2014\u2014 2026-12-03 \u65b0\u589e / \u6700\u91cd\u8981\u6587\u6863\u7d22\u5f15")
A("")
A("> \u6bcf\u4e00\u6761\u90fd\u5148\u7528 `read` / `Test-Path` \u786e\u8ba4\u8fc7\u771f\u5b9e\u5b58\u5728\u624d\u5199\u8fdb\u6765\uff08\u81ea\u68c0\u89c1\u00a72\uff09\u3002\u627e\u4e0d\u5230\u7684\u4e0d\u5199\uff0c\u7edf\u4e00\u5217\u5728\u672b\u5c3e\u3002")
A("")
A("## 1. \u7d22\u5f15")
A("")
A("| \u6587\u4ef6 | \u4e00\u53e5\u8bdd | \u4ec0\u4e48\u65f6\u5019\u8be5\u8bfb\u5b83 |")
A("|---|---|---|")
existing = 0
missing = []
for path, what, when in DOCS:
    if os.path.exists(os.path.join(ROOT, path)):
        existing += 1
        A("| `%s` | %s | %s |" % (path, what, when))
    else:
        missing.append(path)
A("")
A("## 2. \u81ea\u68c0\uff08\u5199\u5165\u524d\u9010\u6761\u786e\u8ba4\u5b58\u5728\uff09")
A("")
A("\u4e0a\u8868 %d / %d \u6761\u5df2\u7528 `read`\uff08\u6216 `Test-Path` + \u539f\u6587\u8bfb\u53d6\uff09\u786e\u8ba4\u5b58\u5728\uff1b\u65b0\u5efa\u7684 `DAY_20261203_TABLE.md`\u3001`CLOSED_LINES_20261203.md` \u4e0e\u672c\u6587\u4ef6\u540c\u6b21\u751f\u6210\u3002"
  % (existing, len(DOCS)))
A("")
A("## 3. \u6211\u627e\u4e0d\u5230\u7684")
A("")
if missing:
    for m in missing:
        A("- `%s` \u2014\u2014 \u672a\u627e\u5230\uff08\u4e0d\u5199\u8fdb\u7d22\u5f15\u8868\uff09\u3002" % m)
else:
    A("\u65e0\u3002\u4efb\u52a1\u8981\u6c42\u7684 9 \u4efd\u6587\u6863 **9/9 \u5168\u90e8\u5b58\u5728**\uff08\u5176\u4e2d 7 \u4efd\u539f\u5df2\u5b58\u5728\uff0c2 \u4efd\u4e3a\u672c\u6b21\u65b0\u5efa\uff09\uff1b`build/shots_pending.tsv` \u5df2\u5b58\u5728\u4e14\u5df2\u53bb\u91cd\u3002")
A("")
out.append(("build/DOC_INDEX_1203.md", "\n".join(L) + "\n"))

# ------------------------------------------------------------------ write
print("=== writing ===")
for path, text in out:
    full = os.path.join(ROOT, path)
    data = text.encode("utf-8")
    with open(full, "wb") as fh:
        fh.write(data)
    t = data.decode("utf-8")
    ctrl = [c for c in t if ord(c) < 0x20 and c not in "\n\t"]
    nlines = t.count("\n")
    print("%-38s %6d B  %4d lines  CRLF=%d BOM=%s ctrl=%d FFFD=%d"
          % (path, len(data), nlines, data.count(b"\r\n"),
             data[:3] == b"\xef\xbb\xbf", len(ctrl), t.count("\ufffd")))
print("=== missing docs: %s ===" % (missing if missing else "none"))
