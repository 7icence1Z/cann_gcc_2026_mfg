# -*- coding: utf-8 -*-
"""Per-pair conflict matrix for the v1480/v1482 stack, in v940 coordinates.

Mechanism deltas come from `d_<name>.txt` (git diff, one mechanism at a time):
  stack2 / qyplane / gmask / lchain / idrow  : v940 -> <pkg>       (already v940 coords)
  rowseg / hoist                             : v1231-idrow -> pkg (needs a v1231->v940 map)
The map comes from `d_idrow.txt`, which is exactly v940 -> v1231-idrow.

A mechanism's "hot interval" in v940 coordinates:
  * every line it deletes           -> the exact line
  * every block it inserts at `n`   -> the straddle [n, n+1]  (it lands between two lines)
Two mechanisms conflict iff their hot intervals intersect; the intersecting spans are
printed.  Nothing is inferred beyond the diffs themselves.
"""
import io, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ORDER = ["stack2", "qyplane", "gmask", "lchain", "idrow", "rowseg", "hoist"]
HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def parse(fn):
    """-> (hunks, removed_old_lines) ; hunks = [(old0, old_len, new0, new_len)]"""
    L = io.open(os.path.join(HERE, "d_%s.txt" % fn), encoding="utf-8").read().split("\n")
    hunks, rm = [], set()
    i = 0
    while i < len(L):
        m = HUNK.match(L[i])
        if not m:
            i += 1
            continue
        o0, olen = int(m.group(1)), int(m.group(2) or 1)
        n0, nlen = int(m.group(3)), int(m.group(4) or 1)
        hunks.append((o0, olen, n0, nlen))
        # walk the hunk body to collect deleted old lines
        o, n = o0, n0
        j = i + 1
        while j < len(L) and (o < o0 + olen or n < n0 + nlen):
            s = L[j]
            if s.startswith("-"):
                rm.add(o)
                o += 1
            elif s.startswith("+"):
                n += 1
            elif s.startswith(" "):
                o += 1
                n += 1
            else:
                break
            j += 1
        i = j
    return hunks, rm


def v1231_to_v940(hunks_idrow):
    """piecewise map v1231 line -> v940 line (float-free; straddles stay straddles)."""
    segs = []  # (new_lo, new_hi, delta)   v940 = v1231 + delta  inside [new_lo, new_hi]
    for (o0, olen, n0, nlen) in sorted(hunks_idrow, key=lambda h: h[2]):
        # unchanged tail of the hunk: old tail and new tail correspond 1:1
        if olen >= 1 and nlen >= 1:
            segs.append((n0, n0 + nlen - 1, o0 - n0))
    return segs


def mapped(n, segs):
    for lo, hi, d in segs:
        if lo <= n <= hi:
            return n + d
    # between hunks: take nearest preceding segment's delta
    best = None
    for lo, hi, d in segs:
        if hi < n:
            best = d
    return n + (best if best is not None else 0)


def hot(name, hunks, rm, segs):
    """set of v940-coordinate lines/intervals the mechanism touches."""
    out = set()
    is1231 = name in ("rowseg", "hoist")
    for o in rm:
        out.add(mapped(o, segs) if is1231 else o)
    for (o0, olen, n0, nlen) in hunks:
        if nlen > olen:                      # pure insertion at boundary o0+olen-1 | o0+olen
            b = (o0 + olen - 1) if olen else (o0 - 1)
            out.add(mapped(b, segs) if is1231 else b)
            out.add(mapped(b + 1, segs) if is1231 else b + 1)
    return out


def main():
    d = {}
    for nm in ORDER:
        h, rm = parse(nm)
        d[nm] = (h, rm)
    segs = v1231_to_v940(d["idrow"][0])
    hotmap = {nm: hot(nm, *d[nm], segs) for nm in ORDER}
    rows = []
    for nm in ORDER:
        hs = d[nm][0]
        rows.append("%-8s hunks=%-3d delete_lines=%-4d insert_blocks=%-3d v940-span=[%d..%d]" % (
            nm, len(hs), len(d[nm][1]),
            sum(1 for h in hs if h[3] > h[1]), min(hotmap[nm]), max(hotmap[nm])))
    out = ["# 逐对冲突矩阵（v940 行号口径）", "", "```"] + rows + ["```", ""]
    out.append("| 对 | 交集（v940 行） | 相交类型 |")
    out.append("|---|---|---|")
    pairs = 0
    for i in range(len(ORDER)):
        for j in range(i + 1, len(ORDER)):
            a, b = ORDER[i], ORDER[j]
            inter = sorted(hotmap[a] & hotmap[b])
            if not inter:
                continue
            pairs += 1
            # classify: shared deleted line vs shared straddle point
            shared_rm = sorted(d[a][1] & d[b][1]) if a[:5] != "rowseg" and b[:5] != "rowseg" else []
            spans, cur = [], [inter[0], inter[0]]
            for x in inter[1:]:
                if x == cur[1] + 1:
                    cur[1] = x
                else:
                    spans.append(tuple(cur))
                    cur = [x, x]
            spans.append(tuple(cur))
            kind = []
            if inter:
                kind.append("同址" if any(abs(x - y) <= 1 for x in inter for y in inter) else "同区")
            if a in ("lchain",) or b in ("lchain",):
                kind.append("结构冲突（整段循环被包/被搬）")
            out.append("| `%s` × `%s` | %s | %s |" % (
                a, b, ", ".join("%d-%d" % s if s[0] != s[1] else "%d" % s[0] for s in spans),
                "；".join(kind)))
    out.append("")
    out.append("相交对数 = %d / %d（不相交的对不列出）。" % (pairs, len(ORDER) * (len(ORDER) - 1) // 2))
    out.append("")
    out.append("## 邻接对（差 1 行，行集合不相交但落在同一语句/同一块边界上 —— 这类在文本层"
               "看不出来，只能靠插桩抓）")
    out.append("")
    out.append("| 对 | 最近距离（v940 行） |")
    out.append("|---|---|")
    near = 0
    for i in range(len(ORDER)):
        for j in range(i + 1, len(ORDER)):
            a, b = ORDER[i], ORDER[j]
            if hotmap[a] & hotmap[b]:
                continue
            d = min(abs(x - y) for x in hotmap[a] for y in hotmap[b])
            if d <= 1:
                near += 1
                out.append("| `%s` × `%s` | %d |" % (a, b, d))
    out.append("")
    out.append("邻接对数 = %d。" % near)
    io.open(os.path.join(HERE, "matrix.txt"), "w", encoding="utf-8", newline="\n").write("\n".join(out) + "\n")
    print("\n".join(out))


main()
