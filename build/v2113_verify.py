# -*- coding: utf-8 -*-
"""v2113-c4-csr-fast 定点验证（40 线程真同步 CSR 路径）。

Part 1（全量，15 例）：A 列 = 出厂标量链、B 列 = RadiusGlobalCSR（40 核）。
   判据：A==B 逐字节、ok=40/40、nqsum==m、unwritten=0/0、viol=0、用例行尾 PASS。
Part 2（机制 ON/OFF 等价，5 例）：把 c4f 强制成 false 编一份，跑同一批用例，
   与 v2113 原件逐字节比 —— 证明「机制 A」只改标量条数、**不改任何输出**。
注：本包未改 US4 薄路一行（prefire 差分 48 行全在 RadiusGlobalCSR 内），故不重复跑 Part 1 of v2110。
"""
import io
import os
import pathlib
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = pathlib.Path(r"D:\cann_gcc_2026_mfg")
PKG = "v2113-c4-csr-fast"
KERNEL = ROOT / "ops" / "radius" / PKG / "op_kernel" / "radius.cpp"
OUTD = ROOT / "build" / "v2113_verify_out"          # 深度必须恰好是 build/<dir>/x.py（子脚本按 HERE/../.. 求 ROOT）
OUTD.mkdir(parents=True, exist_ok=True)
OUTD2 = ROOT / "build" / "v2113off_verify_out"
OUTD2.mkdir(parents=True, exist_ok=True)
CHILD_SRC = (ROOT / "build" / "v2108_verify" / "_run_v2108_child.py").read_text(encoding="utf-8")

CASES = [
    # name, n, m, d, k, r, f16, ign, same, hot, hit, want_Gs, want_Cp, want_part(仅文档)
    ('c4-n16384-r010',  16384, 16384, 2, 64, 0.1000, 0, 0, 0, 0, 1, 32, 1024, 0),
    ('c4-n20480-r015',  20480, 20480, 2, 64, 0.1500, 0, 0, 0, 0, 1, 32, 1024, 0),
    ('c4-n24576-r035',  24576,  4096, 2, 64, 0.3500, 0, 0, 0, 0, 1, 32, 1024, 0),
    ('c4-m16384',       20480, 16384, 2, 64, 0.1500, 0, 0, 0, 0, 1, 32, 1024, 0),
    ('c4-m81920',       20480, 81920, 2, 64, 0.1500, 0, 0, 0, 0, 1, 32, 1024, 0),
    ('c4-same-ign',     16384, 16384, 2, 64, 0.1500, 0, 1, 1, 0, 1, 32, 1024, 0),
    ('c4-hot',          16384,  8192, 2, 64, 0.1500, 0, 0, 0, 1, 1, 32, 1024, 0),
    ('c4-k32-m8k',      16384,  8192, 2, 32, 0.1260, 0, 0, 0, 0, 1, 32, 1024, 0),
    ('c3-f16-k32',      16384,   800, 2, 32, 0.1260, 1, 0, 0, 0, 1, 24,  576, 0),
    ('c3-f16-k32-same', 16384,   800, 2, 32, 0.1260, 1, 1, 1, 0, 1, 24,  576, 0),
    ('c6-k3-fb',         4096, 32768, 2,  3, 0.1260, 0, 0, 0, 0, 0,  0,    0, 0),   # 继承口径：k=3 一致回退（与父包同）
    ('c6-k15-n4k',       4096, 32768, 2, 15, 0.1260, 0, 0, 0, 0, 1, 32, 1024, 0),
    ('c6-k31-n4k',       4096, 32768, 2, 31, 0.1260, 0, 0, 0, 0, 1, 32, 1024, 0),
    ('c5-d3-k64',       32768,  5120, 3, 64, 0.1000, 0, 0, 0, 0, 1, 10, 1000, 0),
    ('c5-d3-k32',       16384,  4096, 3, 32, 0.1500, 0, 0, 0, 0, 1, 10, 1000, 0),
]
HIT = dict((c[0], c[10]) for c in CASES)
CASE_RE = re.compile(r"^\s+(\S+)\s+n=(\d+)\s+m=(\d+)\s+d=(\d)\s+k=(\d+)\s+r=([\d.]+)\s+"
                     r"f16=(\d)\s+ign=(\d)\s+same=(\d)\s+hot=(\d)\s+A==B:\s*(\w+)\s+"
                     r"ok=(\d+)/(\d+)\s+nqsum=(\d+)/(\d+)\s+unw=(\d+)/(\d+).*?viol=(\d+)\s+(PASS|FAIL)")


def mk_child(kernel, outd, cases, tag):
    outd.mkdir(parents=True, exist_ok=True)
    src = CHILD_SRC.replace("PKG = 'v2108-c6-csr-unlock'", "PKG = '%s'" % tag)
    src = src.replace(r"OUTD = r'D:\cann_gcc_2026_mfg\build\v2108_verify\_out'", "OUTD = r'%s'" % outd)
    kline = "KERNEL = r'%s'" % kernel
    src = re.sub(r"^KERNEL = .*$", lambda _m: kline, src, count=1, flags=re.M)
    assert "KERNEL = r'%s'" % kernel in src, "KERNEL 行没替换上"
    out, in_cases = [], False
    for ln in src.splitlines():
        if ln.startswith("CASES = ["):
            in_cases = True
            out.append("CASES = [")
            for c in cases:
                out.append("    " + repr(c).replace('"', "'") + ",")
            out.append("]")
            continue
        if in_cases:
            if ln.strip() == "]":
                in_cases = False
            continue
        out.append(ln)
    f = outd / ("_run_%s.py" % tag)
    f.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
    return f


def run_child(f):
    p = subprocess.run([sys.executable, "-X", "utf8", "-B", str(f)],
                       capture_output=True, text=True, encoding="utf-8")
    return p.stdout or "", p.stderr or ""


# ============================ Part 1：全量 ============================
print("=== PART 1: 40 线程真同步 CSR，A 列（标量链）vs B 列（%s）===" % PKG)
out1, err1 = run_child(mk_child(str(KERNEL), OUTD, CASES, "v2113"))
parsed = [m.groups() for m in (CASE_RE.match(l) for l in out1.splitlines()) if m]
if err1.strip():
    print("STDERR(截断):", err1[-1500:])
bad = 0
print("  %-20s %-6s %-8s %-10s %-7s %-6s %-5s %s" % ("case", "A==B", "ok", "nqsum", "unw", "viol", "verdict", "PFX/PART/Gs/Cp"))
prov = {}
for g in parsed:
    name = g[0]; eq = g[10]; ok = int(g[11]); nok = int(g[12])
    nqs = g[13]; nqm = g[14]; u0 = int(g[15]); u1 = int(g[16]); viol = int(g[17]); vd = g[18]
    want_ok = 40 if HIT.get(name, 1) else 0
    okk = (eq == "True") and (ok == want_ok) and (nqs == nqm) and (u0 == 0) and (u1 == 0) and (viol == 0) and (vd == "PASS")
    pc = "?"
    for _l in out1.splitlines():
        if ("  " + name + " ") in _l and "Gs/Cp=" in _l:
            _m = re.search(r"pfx=(\d+) part=(\d+).*?Gs/Cp=(\d+)/(\d+)", _l)
            if _m:
                pc = "pfx=%s part=%s %s/%s" % _m.groups()
            break
    prov[name] = (pc, "")
    if not okk:
        bad += 1
    print("  %-20s %-6s %-8s %-10s %-7s %-6s %-5s %s" % (name, eq, "%d/%d" % (ok, nok),
          "%s/%s" % (nqs, nqm), "%d/%d" % (u0, u1), viol, "PASS" if okk else "FAIL", pc))
print("  Part1: %d 例，通过 %d，失败 %d" % (len(parsed), len(parsed) - bad, bad))
if len(parsed) != len(CASES):
    print("  !! 解析到 %d 例 != 提交 %d 例" % (len(parsed), len(CASES)))
    bad += 1
if bad:
    print(out1[-4000:])
    raise SystemExit("PART 1 FAIL")

# ============================ Part 2：机制 ON/OFF 等价 ============================
print()
print("=== PART 2: 机制 A ON/OFF 逐字节等价（把 c4f 强制 false 再编一份）===")
src = KERNEL.read_text(encoding="utf-8")
GATE = "const bool c4f = (DD == 2) && !FP16 && !kW;"
assert src.count(GATE) == 1, "c4f 闸门行不唯一"
offp = OUTD2 / "radius.cpp"
offp.parent.mkdir(parents=True, exist_ok=True)
offp.write_text(src.replace(GATE, "const bool c4f = false;   // [verify] 机制强制关闭"), encoding="utf-8", newline="\n")
SUB = [c for c in CASES if c[0] in ("c4-n16384-r010", "c4-n20480-r015", "c4-m81920",
                                    "c4-same-ign", "c3-f16-k32", "c5-d3-k32", "c6-k15-n4k")]
out2, err2 = run_child(mk_child(str(offp), OUTD2, SUB, "v2113off"))
if err2.strip():
    print("STDERR(OFF 截断):", err2[-1500:])
parsed2 = [m.groups() for m in (CASE_RE.match(l) for l in out2.splitlines()) if m]
bad2 = 0
for g in parsed2:
    name = g[0]
    a = io.open(OUTD / ("_%s_B.bin" % name), "rb").read()
    b = io.open(OUTD2 / ("_%s_B.bin" % name), "rb").read()
    eqv = (a == b)
    okk = (g[10] == "True") and (int(g[11]) == 40) and (g[13] == g[14]) and (int(g[15]) == 0) and (int(g[16]) == 0) and (int(g[17]) == 0)
    okv = eqv and okk
    bad2 += (not okv)
    print("  %-20s ON==OFF: %-5s  A==B: %-5s ok=%s/%s unw=%s/%s viol=%s  %s"
          % (name, eqv, g[10], g[11], g[12], g[15], g[16], g[17], "OK" if okv else "MISMATCH"))
print("  Part2: %d 例，等价 %d，不等价 %d" % (len(parsed2), len(parsed2) - bad2, bad2))
if len(parsed2) != len(SUB) or bad2:
    raise SystemExit("PART 2 FAIL")

# ============================ 仪器读数 ============================
print()
print("=== 仪器读数（B 列探针，逐核汇总；来自 RadiusProbeHook 8/9/14/15 + 排池栈）===")
for c in CASES:
    name = c[0]
    line = [l for l in out1.splitlines() if l.strip().startswith("h=")]
    blk = out1.split(name, 1)[1][:900] if name in out1 else ""
    mh = re.search(r"(h=\d+\s+used\(spOK\)=.*)", blk)
    md = re.search(r"PROBE spok=(\d+) nosok=(\d+) batch=(\d+)", blk)
    ms = re.search(r"sort32=(\d+) mrgsort=(\d+) viol=(\d+)", blk)
    print("  %-20s %s %s %s" % (name,
          ("PROBE spok=%s nosok=%s batch=%s" % md.groups()) if md else "",
          ("sort32=%s mrgsort=%s viol=%s" % ms.groups()) if ms else "",
          (mh.group(1)[:210] if mh else "")))
print()
print("RESULT: PASS  (Part1 %d 例 A==B && ok=40/40 && unw=0/0 && viol=0；Part2 %d 例 ON==OFF)"
      % (len(parsed), len(parsed2)))
