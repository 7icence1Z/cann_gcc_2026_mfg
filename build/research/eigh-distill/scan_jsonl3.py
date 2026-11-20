#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""第三遍：逐队挑出最大 eigh kernel 文件（用于识别前三名 8279/6602/8977 行）+ 全提交关键词画像。"""
import io, json, os, re, collections

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
DS = os.path.join(ROOT, "refs", "算子库_JSONL数据集", "算子库_JSONL")
OUT = os.path.join(ROOT, "build", "research", "eigh-distill", "scan_out3.txt")
fout = io.open(OUT, "w", encoding="utf-8", newline="\n")


def w(*a):
    fout.write(" ".join(str(x) for x in a) + "\n")


KW = collections.OrderedDict([
    ("cube", r"Mmad|Matmul<|matmul_intf|SetMadType|USE_CUBE"),
    ("STEDC", r"stedc|Stedc|STEDC|secular|dc_?split"),
    ("Sturm", r"Sturm|sturm|bisect"),
    ("tile", r"block64|Block64|n2Ub|kN200|tile|Tile"),
    ("LAPACK", r"dsteqr|dstedc|dsytrd|dlaed|dlarre|dstemr"),
    ("QL", r"\bQL\b|ql_|tqli|Jacobi|sweep"),
    ("DataCopy", r"DataCopy"),
    ("TQue", r"TQue|TPipe|InitBuffer"),
    ("dbuf", r"EVENT_ID1|ping|pong|double.?buf|prefetch|Lookahead"),
    ("GetVal", r"GetValue|SetValue"),
    ("ws", r"GetUserWorkspace|GetSysWorkSpacePtr"),
    ("resident", r"Resident|resident|n2Ub|whole"),
    ("Mask", r"SetVectorMask|BinaryRepeatParams|Brcb|GatherMask"),
    ("MulAdd", r"MulAddDst|MulAdd"),
])

teams = collections.OrderedDict()   # team -> {"files":[(rel,lines,bytes,key)], "kw":Counter, "code_lines":n}
with io.open(os.path.join(DS, "code_elec.jsonl"), encoding="utf-8", newline="") as f:
    for ln, line in enumerate(f, 1):
        line = line.strip()
        if not line:
            continue
        low = line.lower()
        if "eigh" not in low and "submissioins" not in low:
            continue
        d = json.loads(line)
        p = (d.get("path") or "").replace("\\", "/")
        m = re.search(r"submissioins/([^/]+)/code/(.+)$", p)
        if not m:
            continue
        team, rel = m.group(1), m.group(2)
        t = teams.setdefault(team, {"files": [], "kw": collections.Counter(), "lines": 0})
        L = int(d.get("lines") or 0)
        t["lines"] += L
        c = d.get("content") or ""
        for k, rx in KW.items():
            if re.search(rx, c):
                t["kw"][k] += 1
        rl = rel.lower()
        if "eigh" in rl and (rl.endswith(".cpp") or rl.endswith(".h") or rl.endswith(".hpp") or rl.endswith(".cce")):
            t["files"].append((rel, L, int(d.get("bytes") or 0), d.get("id")))

w("team | 全提交行数 | 最大 eigh 源文件 | 行 | 字节")
w("-" * 110)
for team, t in teams.items():
    if not t["files"]:
        continue
    big = max(t["files"], key=lambda x: x[2])
    w("%-26s %7d  %-46s %6d %8d" % (team, t["lines"], big[0], big[1], big[2]))
    if big[1] in (8279, 6602, 8977) or abs(big[1] - 8279) < 40 or abs(big[1] - 6602) < 40 or abs(big[1] - 8977) < 40:
        w("     ^^^^^ 行数贴近前三名之一")

w("")
w("=" * 110)
w("关键词画像（整份提交，文件计次）")
w("=" * 110)
for team, t in sorted(teams.items(), key=lambda kv: -kv[1]["lines"]):
    if not t["files"]:
        continue
    w("%-26s 总行=%-7d %s" % (team, t["lines"],
                              ", ".join("%s×%d" % (k, n) for k, n in t["kw"].most_common())))

w("")
w("=" * 110)
w("每队 eigh 源文件清单（行数 >= 800 的）")
w("=" * 110)
for team, t in teams.items():
    big = [x for x in sorted(t["files"], key=lambda x: -x[1]) if x[1] >= 800]
    if not big:
        continue
    w("### %s" % team)
    for rel, L, B, i in big:
        w("    %-60s lines=%-6d bytes=%-8d key=%s" % (rel, L, B, i))

fout.close()
print("OK ->", OUT)
