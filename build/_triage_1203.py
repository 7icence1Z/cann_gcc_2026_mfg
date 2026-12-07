# -*- coding: utf-8 -*-
"""1203 紧急盘点：全 8/8 Pass 历史提交的逐格历史最低 µs。只读，不改包。"""
import io, os, re, hashlib, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NUM = re.compile(r"^[0-9]+(?:\.[0-9]+)?$")
SID = re.compile(r"^6b0[0-9a-f]{18}$")
VAR = re.compile(r"^v\d+")
DATE = re.compile(r"(\d{4}-\d\d-\d\d)")
BAD = re.compile(r"Wrong Answer|Compile Error|Runtime Error|Skipped|\bWA\b|\bRE\b")
LEAD = re.compile(r"^([0-9]+(?:\.[0-9]+)?)")


def _one(tok):
    if "(WA)" in tok or "(RE)" in tok or tok.strip() in ("-", ""):
        return None
    m = LEAD.match(tok.strip())
    return float(m.group(1)) if m else None


def cells_of(line):
    f = [x.strip() for x in line.split("\t")]
    # 情况一：一整段 ' / ' 内联，恰好 8 个
    for x in f:
        if " / " in x:
            parts = [y.strip() for y in x.split(" / ")]
            if len(parts) == 8:
                return [_one(y) for y in parts]
    # 情况二：8 个独立的表格数字字段（可能前面多一个 score，或 'x/8' 字段）
    flat = [x for x in f if not re.match(r"^[0-9]+/[0-9]+$", x)]
    nums = [float(x) for x in flat if NUM.match(x)]
    if len(nums) >= 9:
        return nums[-8:]
    if len(nums) == 8:
        return nums
    return None


def load():
    rows = []
    p = os.path.join(ROOT, "build", "shotlog.tsv")
    for raw in io.open(p, encoding="utf-8", errors="replace"):
        line = raw.rstrip("\r\n")
        if not line.strip() or line.startswith("#"):
            continue
        f = [x.strip() for x in line.split("\t")]
        var = next((x for x in f if VAR.match(x)), "")
        sid = next((x for x in f if SID.match(x)), "")
        d = DATE.search(line)
        cs = cells_of(line)
        ok = ("Pass" in line) and not BAD.search(line)
        if cs and var:
            rows.append((var, sid, d.group(0) if d else "", cs, ok))
    return rows


def main():
    rows = load()
    P = [r for r in rows if r[4] and sum(1 for c in r[3] if c is not None) >= 7]
    print("shotlog 带八格读数行 = %d ；其中 8/8 Pass = %d" % (len(rows), len(P)))
    print()
    BEST = {}
    for i in range(8):
        c = sorted([(r[3][i], r[0], r[1], r[2]) for r in P if r[3][i] is not None],
                   key=lambda x: x[0])
        BEST[i] = c
        if not c:
            print("c%d  <无读数>" % (i + 1))
            continue
        v0 = c[0][0]
        near = [x for x in c if x[0] <= v0 * 1.01]
        print("c%-2d 最低 %8.3f  %-30s %s %s    (同窗 +1%% 内 %d 个包)"
              % (i + 1, v0, c[0][1][:30], c[0][2][:8], c[0][3], len(near)))
        for v, n, s, d in c[1:4]:
            print("      次   %8.3f  %-30s %s %s" % (v, n[:30], s[:8], d))
    print()
    print("=== 合并 8 格最优的理论最好（每格取历史最小）===")
    tot = 0.0
    for i in range(8):
        if BEST[i]:
            print("  c%d %8.3f  <- %s" % (i + 1, BEST[i][0][0], BEST[i][0][1]))
    return BEST


MK = ["RadiusSmallDirect", "perCore", "used+need>u.capacity", "used>u.packet",
      "isLast", "o0tie", "const int64_t NB", "wide_axis", "GRID_QMAX", "Flat",
      "ASCENDC_TPL_KERNEL_TYPE_SEL", "MrgSort", "CreateVecIndex"]


def markers(pkg):
    k = os.path.join(ROOT, "ops", "radius", pkg, "op_kernel", "radius.cpp")
    h = os.path.join(ROOT, "ops", "radius", pkg, "op_host", "radius.cpp")
    if not os.path.exists(k):
        return None
    b = open(k, "rb").read()
    t = b.decode("utf-8", "replace")
    nosp = t.replace(" ", "")
    o = {"pkg": pkg, "kb": len(b) // 1024, "md5": hashlib.md5(b).hexdigest()[:12],
         "lines": t.count("\n"),
         "mark": {m: (nosp.count(m.replace(" ", "")) if " " in m else t.count(m)) for m in MK},
         "NB": [l.strip() for l in t.split("\n") if "const int64_t NB" in l][:1]}
    if os.path.exists(h):
        th = io.open(h, encoding="utf-8", errors="replace").read()
        o["h_sel"] = th.count("ASCENDC_TPL_SEL_PARAM")
        o["h_wide"] = th.count("wide_axis")
    return o


def show(pkgs):
    for p in pkgs:
        m = markers(p)
        if not m:
            print("--- %-30s MISSING" % p)
            continue
        print("--- %-30s %3dKB %5d行 md5=%s" % (p, m["kb"], m["lines"], m["md5"]))
        print("     NB: %s" % (m["NB"][0][:110] if m["NB"] else "-"))
        print("     %s" % {k: v for k, v in m["mark"].items() if v})
        if "h_sel" in m:
            print("     host: SEL_PARAM=%d wide_axis=%d" % (m["h_sel"], m["h_wide"]))


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "m":
        show(sys.argv[2:])
    else:
        main()
