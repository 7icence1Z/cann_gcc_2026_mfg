# -*- coding: utf-8 -*-
# audit46: 精度刻度取证。只读 build/shots_cache.json，不联网。
from fractions import Fraction
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "build" / "shots_cache.json"
OUT = Path(__file__).resolve().parent / "grid.txt"

data = json.loads(CACHE.read_text(encoding="utf-8"))

# shotlog 时间行做辅助（拿时间戳排序）
tstamp = {}
sl = (ROOT / "build" / "shotlog.tsv")
if sl.exists():
    for line in sl.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\s*(\d\d:\d\d:\d\d)\s+(\S+)", line)
        if m:
            tstamp.setdefault(m.group(2), m.group(1))

rows = []
for sid, rec in data.items():
    cases = rec.get("cases") or []
    c1 = cases[0] if len(cases) > 0 else {}
    c2 = cases[1] if len(cases) > 1 else {}
    rows.append({
        "sid": sid,
        "variant": rec.get("variant", "?"),
        "fetched": rec.get("fetched", ""),
        "c1p": c1.get("prec"), "c1s": c1.get("status"), "c1t": c1.get("time_us"),
        "c2p": c2.get("prec"), "c2s": c2.get("status"), "c2t": c2.get("time_us"),
    })

rows.sort(key=lambda r: r["fetched"])

lines = []
w = lines.append

w("== 全部判题缓存记录（按 fetched 升序）==")
w("idx variant                sid8      case1_status prec1        t1_us   case2_status prec2        t2_us")
for i, r in enumerate(rows, 1):
    w("%3d %-22s %-9s %-12s %-12s %-7s %-12s %-12s %-7s" % (
        i, r["variant"], r["sid"][:8], r["c1s"], repr(r["c1p"]), r["c1t"], r["c2s"], repr(r["c2p"]), r["c2t"]))

c2 = [r for r in rows if r["c2s"] in ("Wrong Answer", "Pass", "Time Limit Exceeded") and r["c2p"] is not None]
c1 = [r for r in rows if r["c1s"] in ("Wrong Answer", "Pass") and r["c1p"] is not None]

w("")
w("== 用例 2 精确值 / 刻度检验 ==")
w("variant                p(raw)                     p*160        p*75         p*80         p*2400       p*4800      最小分母")
for r in c2:
    p = r["c2p"]
    f = Fraction(p).limit_denominator(10_000_000)
    w("%-22s %-26s %-12.6f %-12.6f %-12.6f %-12.2f %-12.2f %d" % (
        r["variant"], repr(p), p * 160, p * 75, p * 80, p * 2400, p * 4800, f.denominator))

def check_grid(pairs, D):
    bad = []
    for name, p in pairs:
        x = p * D
        if abs(x - round(x)) > 1e-6:
            bad.append((name, p, x))
    return bad

pairs2 = [(r["variant"], r["c2p"]) for r in c2]
pairs1 = [(r["variant"], r["c1p"]) for r in c1]

w("")
w("== 逐 D 检验：用例 2 是否全部落在 1/D 网格上 ==")
for D in (75, 80, 150, 160, 300, 320, 400, 480, 1600, 2400, 4800):
    bad = check_grid(pairs2, D)
    w("D=%-5d 不合网格的读数 %d 条 %s" % (D, len(bad), "" if not bad else [n for n, _, _ in bad][:6]))

w("")
w("== 逐 D 检验：用例 1 是否全部落在 1/D 网格上 ==")
for D in (75, 160, 1600, 2400, 4800):
    bad = check_grid(pairs1, D)
    w("D=%-5d 不合网格的读数 %d 条 %s" % (D, len(bad), "" if not bad else [n for n, _, _ in bad][:6]))

# 最小正差
vals = sorted({Fraction(r["c2p"]).limit_denominator(10_000_000) for r in c2})
diffs = [vals[i + 1] - vals[i] for i in range(len(vals) - 1)]
if diffs:
    w("")
    w("用例 2 去重后 %d 个不同读数；最小正差 = %s = %.6f（= 1/%s）" % (
        len(vals), min(diffs), float(min(diffs)), 1 / min(diffs) if min(diffs) else "inf"))

# 主 agent 三个预测的精确性检验
w("")
w("== AGENTS.md 0.2 三个预测的精确性检验 ==")
checks = [
    ("v169 预测 38/75", Fraction(38, 75), Fraction(0.50625).limit_denominator(10**7)),
    ("v115 预测 48/75", Fraction(48, 75), Fraction(0.5875).limit_denominator(10**7)),
    ("v115 预测 48/75 vs 0.70", Fraction(48, 75), Fraction(0.70).limit_denominator(10**7)),
    ("v187 预测 11*64/4800", Fraction(11 * 64, 4800), Fraction(0.15).limit_denominator(10**7)),
    ("v187 预测 11*64/4800 vs 1:1 - 64*32/2400", Fraction(1) - Fraction(64 * 32, 2400), Fraction(11 * 64, 4800)),
]
for name, pred, obs in checks:
    w("%-40s 预测=%-12s (x160=%.4f, x75=%.4f)  实测=%-10s (x160=%.2f, x75=%.4f)" % (
        name, str(pred), float(pred) * 160, float(pred) * 75, str(obs), float(obs) * 160, float(obs) * 75))

w("")
w("== 若 2E=4800（即 E=2400）时的整数解 ==")
for r in c2:
    p = r["c2p"]
    w("%-22s p*4800 = %9.3f  -> matched=%-6s  槽数(matched/2)=%.3f" % (
        r["variant"], p * 4800, round(p * 4800), p * 4800 / 2))

w("")
w("== 若 2E=160 时的整数解 ==")
for r in c2:
    p = r["c2p"]
    w("%-22s p*160 = %8.3f -> matched=%-5s" % (r["variant"], p * 160, round(p * 160)))

OUT.write_text("\n".join(lines), encoding="utf-8")
print("\n".join(lines))
