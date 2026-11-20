#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""第二遍：按提交/队伍聚合 eigh，并按"大 n 策略"关键词分类；同时找 radius 实现。"""
import io, json, os, re, collections

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
DS = os.path.join(ROOT, "refs", "算子库_JSONL数据集", "算子库_JSONL")
OUT = os.path.join(ROOT, "build", "research", "eigh-distill", "scan_out2.txt")
fout = io.open(OUT, "w", encoding="utf-8", newline="\n")


def w(*a):
    fout.write(" ".join(str(x) for x in a) + "\n")


KW = collections.OrderedDict([
    ("cube/Mmad", r"Mmad|Matmul|matmul_intf|USE_CUBE|KERNEL_TYPE_MIX_AIC"),
    ("STEDC/分治", r"stedc|Stedc|STEDC|dc_?split|Cuppen|secular"),
    ("Sturm二分", r"Sturm|sturm|bisect|Bisect"),
    ("分块头文件", r"block64|large_block|tile|Tile|block_"),
    ("LAPACK名(dsteqr等)", r"dsteqr|dstedc|dsytrd|dlaed|dlarre|dstemr|dsyev"),
    ("QL/Jacobi", r"\bQL\b|ql_|tqli|Jacobi|jacobi|sweep"),
    ("DataCopy", r"DataCopy"),
    ("TQue/TBuf", r"TQue|TBuf|TPipe|InitBuffer"),
    ("双缓冲/流水", r"double.?buffer|ping.?pong|pipeline|Pipeline|EVENT_ID1|prefetch"),
    ("GetValue/SetValue", r"GetValue|SetValue"),
    ("workspace非0", r"GetUserWorkspace|GetSysWorkSpacePtr|GetWorkspaceSizes"),
    ("整矩阵常驻", r"Resident|resident|whole.?matrix|fullN|n2Ub"),
])

# ---------------- code_elec: 聚合 eigh ----------------
w("=" * 70)
w("## A. code_elec.jsonl —— eigh 提交（按队伍聚合）")
w("=" * 70)
subs = collections.OrderedDict()   # team -> list of (path, lines, bytes, id, content-len)
with io.open(os.path.join(DS, "code_elec.jsonl"), encoding="utf-8", newline="") as f:
    for ln, line in enumerate(f, 1):
        line = line.strip()
        if not line:
            continue
        if "eigh" not in line.lower():
            continue
        d = json.loads(line)
        p = d.get("path", "") or ""
        low = p.lower()
        if "/eigh/" not in low and "\\eigh\\" not in low and p.endswith("eigh.cpp"):
            # 只保留 eigh 算子目录下的文件
            if "eigh" not in os.path.basename(low):
                continue
        # 提交根 = .../submissioins/<team>/code/...
        m = re.search(r"submissioins/([^/]+)/code/(.+)$", p.replace("\\", "/"))
        team = m.group(1) if m else "(unknown)"
        rel = m.group(2) if m else p
        subs.setdefault(team, []).append((rel, d.get("lines"), d.get("bytes"), d.get("id"), len(d.get("content") or "")))

w("eigh 提交队伍数 =", len(subs))
for team, lst in subs.items():
    tot_l = sum(int(x[1] or 0) for x in lst)
    tot_b = sum(int(x[2] or 0) for x in lst)
    w("")
    w("### team = %s   文件数 = %d   总行数 = %d   总字节 = %d" % (team, len(lst), tot_l, tot_b))
    for rel, l, b, i, cl in sorted(lst, key=lambda x: -(int(x[2] or 0))):
        w("   - %-58s lines=%-6s bytes=%-8s key=%s" % (rel, l, b, i))

fout.flush()

# ---------------- 只有 kernel 目录里有 eigh 目录的，分类 ----------------
w("")
w("=" * 70)
w("## B. 每队的 op_kernel 关键词画像（大 n 策略分类）")
w("=" * 70)
prof = collections.OrderedDict()
with io.open(os.path.join(DS, "code_elec.jsonl"), encoding="utf-8", newline="") as f:
    for ln, line in enumerate(f, 1):
        line = line.strip()
        if not line or "eigh" not in line.lower():
            continue
        d = json.loads(line)
        p = (d.get("path") or "").replace("\\", "/")
        if "/eigh/op_kernel/" not in p:
            continue
        m = re.search(r"submissioins/([^/]+)/code/", p)
        team = m.group(1) if m else "(unknown)"
        c = d.get("content") or ""
        hit = [k for k, rx in KW.items() if re.search(rx, c)]
        prof.setdefault(team, {"files": 0, "lines": 0, "kw": collections.Counter(), "kern": 0})
        prof[team]["files"] += 1
        prof[team]["lines"] += int(d.get("lines") or 0)
        for k in hit:
            prof[team]["kw"][k] += 1
w("team | kernel文件 | kernel总行 | 命中关键词（文件数）")
for team, v in sorted(prof.items(), key=lambda kv: -kv[1]["lines"]):
    kw = ", ".join("%s×%d" % (k, n) for k, n in v["kw"].most_common())
    w("- %-24s %3d %7d  %s" % (team, v["files"], v["lines"], kw))

fout.flush()

# ---------------- code_cann: radius ----------------
w("")
w("=" * 70)
w("## C. code_cann.jsonl —— radius")
w("=" * 70)
n_all = 0
cand = []
with io.open(os.path.join(DS, "code_cann.jsonl"), encoding="utf-8", newline="") as f:
    for ln, line in enumerate(f, 1):
        line = line.strip()
        if not line:
            continue
        n_all += 1
        low = line.lower()
        if "radius" not in low:
            continue
        d = json.loads(line)
        p = (d.get("path") or "")
        lang = (d.get("lang") or "")
        c = d.get("content") or ""
        cand.append((ln, d.get("id"), p, lang, d.get("lines"), d.get("bytes"),
                     len(re.findall(r"\bRadius\b", c)), "DataCopy" in c, "SetValue" in c,
                     "aster_radius" in c or "05-Radius" in p or "radius" in p.lower() and lang in ("cpp", "h", "cce")))
w("总记录 =", n_all, " 含 radius 字样 =", len(cand))
cpp = [x for x in cand if x[3] in ("cpp", "h", "cce", "cc")]
w("其中 lang ∈ {cpp,h,cce} =", len(cpp))
w("---- 全部含 radius 且是源码的记录 ----")
for ln, i, p, lang, l, b, nrad, dc, sv, _ in sorted(cpp, key=lambda x: -int(x[5] or 0))[:60]:
    w("   - line=%-6d key=%s lang=%-4s lines=%-6s bytes=%-7s Radius标志×%-4d DataCopy=%-5s path=%s"
      % (ln, i, lang, l, b, nrad, dc, p))
w("---- 非源码中含 radius 的（文档，前 25）----")
for ln, i, p, lang, l, b, nrad, dc, sv, _ in [x for x in cand if x[3] not in ("cpp", "h", "cce", "cc")][:25]:
    w("   - key=%s lang=%-9s lines=%-6s path=%s" % (i, lang, l, p))

fout.flush()
fout.close()
print("OK ->", OUT)
