"""tbrev: data-point reverse engineering for the radius leaderboard.

No device access, no compilation: pure arithmetic on judge readings.
All constants come from the task brief (judge readings), except where a
formula is spelled out.
"""
import math
import sys

CLK = 1.803e9          # 1.803 GHz -> 1803 cycle/us
CPUS = 1803.0
LN15 = math.log(1.5)   # 0.405465
FLOOR = 3.860          # us, v2511 pure launch, 19 blocks (our floor, not the machine's)
ENTRY = 0.687 + 0.856 + 0.434   # 1.977 us
BODY1 = 1.410          # us, our c1 body, 2542 cycle, 8192 point-queries/core
BODY1_CYC = 2542.0
PAIRS1 = 153600        # 75*2048
PAIRS1_PC = 8192       # per-core basis of the 1.410 measurement

TBEST = [5.130, 4.450, 30.554, 78.863, 58.754, 30.931, 5.197, 4.587]
TEAMS = {
    "donk666":   [5.330, 4.600, 34.767, 83.719, 61.774, 36.577, 5.397, 4.760],
    "xdInternet":[5.290, 4.603, 34.444, 86.918, 65.382, 30.931, 5.654, 4.980],
    "amber":     [5.157, 4.617, 34.172, 92.744, 68.823, 34.645, 5.380, 4.794],
    "fvjowe":    [5.130, 4.563, 34.610, 94.302, 73.918, 38.860, 5.197, 4.917],
    "shuanglin": [5.217, 4.637, 32.943, 84.787, 58.787, 53.277, 6.153, 5.613],
    "ours":      [6.890, 7.097, 63.061, 421.185, 196.500, 191.500, 7.057, 6.817],
}
CELLS = ["c1", "c2", "c3", "c4", "c5", "c6", "c7", "c8"]


def score(t, tb):
    return 100.0 / (1.0 + math.log(t / tb) / LN15)


def us2cyc(us):
    return us * CPUS


def cyc2us(c):
    return c / CPUS


def line(ch="=", n=96):
    print(ch * n)


def q1():
    line()
    print("Q1  c1: residual body budget after paying OUR floor (3.860 us)")
    line()
    print(f"{'row':<12}{'t(us)':>9}{'(t-F)*1803':>13}{'/153600':>11}{'/8192':>11}"
          f"{'vs our body':>13}")
    rows = [("donk666", TEAMS["donk666"][0]), ("xdInternet", TEAMS["xdInternet"][0]),
            ("amber", TEAMS["amber"][0]), ("fvjowe", TEAMS["fvjowe"][0]),
            ("shuanglin", TEAMS["shuanglin"][0]), ("tbest", TBEST[0]),
            ("ours", TEAMS["ours"][0])]
    for name, t in rows:
        res = us2cyc(t - FLOOR)
        print(f"{name:<12}{t:>9.3f}{res:>13.1f}{res/PAIRS1:>11.5f}"
              f"{res/PAIRS1_PC:>11.4f}{res/BODY1_CYC:>12.3f}x")
    print()
    print(f"our body                  {BODY1:>9.3f}{BODY1_CYC:>13.1f}"
          f"{BODY1_CYC/PAIRS1:>11.5f}{BODY1_CYC/PAIRS1_PC:>11.4f}{1.0:>12.3f}x")
    print()
    # price-law floor for the c1 body
    batches = PAIRS1 / 2048.0
    bpc = math.ceil(batches / 20.0)
    print(f"price-law: 153600/2048 = {batches:g} batches /20 cores -> {bpc} batches/core"
          f" x 9 ops x 73 = {bpc*9*73} cycle = {cyc2us(bpc*9*73):.3f} us")
    print(f"measured body {BODY1_CYC:.0f} cycle = {cyc2us(BODY1_CYC):.3f} us"
          f" -> {BODY1_CYC/(bpc*9):.1f} cycle/op (73 nominal, {100*BODY1_CYC/(bpc*9*73)-100:+.1f}%)")
    print()
    print("component closure: 3.860 + 1.977 + 1.410 = "
          f"{FLOOR+ENTRY+BODY1:.3f} vs measured 6.890 -> +{FLOOR+ENTRY+BODY1-6.890:.3f} us")
    print(f"closure-consistent entry = 6.890 - 3.860 - 1.410 = {6.890-FLOOR-BODY1:.3f} us")
    print()
    print("unit pairings (the only two consistent ways):")
    print(f"  per-core:  donk {us2cyc(5.330-FLOOR)/8192:.4f} vs ours(body) {BODY1_CYC/8192:.4f}")
    print(f"  wall/total:donk {us2cyc(5.330-FLOOR)/153600:.5f} vs ours(body) {BODY1_CYC/153600:.5f}")
    print(f"  MIXED (forbidden): donk {us2cyc(5.330-FLOOR)/153600:.5f} vs ours {BODY1_CYC/8192:.4f}"
          f" -> {BODY1_CYC/8192/(us2cyc(5.330-FLOOR)/153600):.1f}x  <-- == core count")


def q1_scores():
    line()
    print("per-cell scores and 8-cell means (sanity: means must order 1..5)")
    line()
    print(f"{'cell':<5}{'tbest':>8}" + "".join(f"{n:>12}" for n in TEAMS))
    for i, c in enumerate(CELLS):
        print(f"{c:<5}{TBEST[i]:>8.3f}" +
              "".join(f"{score(TEAMS[n][i], TBEST[i]):>12.2f}" for n in TEAMS))
    print(f"{'mean':<5}{'':>8}" +
          "".join(f"{sum(score(TEAMS[n][i], TBEST[i]) for i in range(8))/8:>12.3f}"
                  for n in TEAMS))


def ratios():
    line()
    print("ratio bands over the five top teams (shape-fixed: same judge input)")
    line()
    pairs = [("c2/c1", 1, 0), ("c7/c1", 6, 0), ("c8/c2", 7, 1),
             ("c3/c1", 2, 0), ("c4/c3", 3, 2), ("c5/c4", 4, 3), ("c6/c5", 5, 4)]
    for name, a, b in pairs:
        vals = {n: TEAMS[n][a] / TEAMS[n][b] for n in TEAMS}
        top = [vals[n] for n in TEAMS if n != "ours"]
        lo, hi = min(top), max(top)
        print(f"{name:<6} top5 [{lo:.4f},{hi:.4f}] spread {100*(hi/lo-1):5.1f}%   "
              f"ours {vals['ours']:.4f}  "
              f"{'IN' if lo <= vals['ours'] <= hi else 'OUT'} "
              f"{100*(vals['ours']/hi-1):+.1f}% vs hi")
        print("       " + "  ".join(f"{n[:8]}={vals[n]:.4f}" for n in TEAMS))


def bands():
    line()
    print("Q3 bands: 4-team mean/sd (shuanglin excluded), shuanglin z, ours")
    line()
    pairs = [("c2/c1", 1, 0), ("c7/c1", 6, 0), ("c8/c2", 7, 1),
             ("c3/c1", 2, 0), ("c4/c3", 3, 2), ("c5/c4", 4, 3), ("c6/c5", 5, 4)]
    zs = {}
    for name, a, b in pairs:
        v = {n: TEAMS[n][a] / TEAMS[n][b] for n in TEAMS}
        four = [v[n] for n in ("donk666", "xdInternet", "amber", "fvjowe")]
        mu = sum(four) / 4.0
        sd = math.sqrt(sum((x - mu) ** 2 for x in four) / 3.0)
        z = (v["shuanglin"] - mu) / sd
        zs[name] = z
        print(f"{name:<6} 4-team band [{min(four):.4f},{max(four):.4f}] "
              f"spread {100*(max(four)/min(four)-1):5.1f}%  mu={mu:.4f} sd={sd:.4f}  "
              f"shuanglin {v['shuanglin']:.4f} z={z:+.2f}  ours {v['ours']:.4f} "
              f"({100*(v['ours']/max(four)-1):+.1f}% vs hi)")
    print(f"shuanglin z span = {max(zs.values())-min(zs.values()):.1f} sigma "
          f"({min(zs.values()):+.2f} .. {max(zs.values()):+.2f})")


def q2():
    line()
    print("Q2  c4 absolute table (n/40 = 600 points/core per the brief), m unknown")
    line()
    for name in ("donk666", "ours"):
        t = TEAMS[name][3]
        cyc = us2cyc(t)
        print(f"{name:<10} t={t:9.3f} us  cyc={cyc:10.1f}")
        for m in (2550, 5100, 10240, 20480):
            ppc = 600.0 * m / 40.0
            print(f"    m={m:5d} (m_pc={m/40:6.1f})  pairs/core={ppc:10.0f}"
                  f"  cycle/pair={cyc/ppc:8.4f}")
    r = TEAMS["ours"][3] / TEAMS["donk666"][3]
    print(f"ratio ours/donk = {r:.4f} (m-free: same shape, same pair count)")
    print(f"closed form: donk 150945/(600*m/40) = {us2cyc(TEAMS['donk666'][3])/15:.1f}/m ;"
          f" ours {us2cyc(TEAMS['ours'][3])/15:.1f}/m")
    print()
    print("c1<->c7 dtype delta (same m,n; assumes d(b)=d(c)=0):")
    print(f"{'team':<12}{'dt(us)':>8}{'dcyc':>8}{'d(cycle/pair_core)':>20}{'% of 0.310':>12}")
    for n in TEAMS:
        d = TEAMS[n][6] - TEAMS[n][0]
        dp = us2cyc(d) / PAIRS1_PC
        print(f"{n:<12}{d:>8.3f}{us2cyc(d):>8.1f}{dp:>20.5f}{100*dp/(BODY1_CYC/PAIRS1_PC):>11.2f}%")
    print()
    print("implied m under one-cost-law (ASSUMPTION, not reverse-solvable):")
    n4, n5 = 20480.0, 61440.0
    m5 = 5100.0
    r45 = TEAMS["donk666"][3] / TEAMS["donk666"][4]
    m4 = m5 * r45 * (n5 / n4)
    r35 = TEAMS["donk666"][2] / TEAMS["donk666"][4]
    m3 = m5 * r35 * (n5 / 17515.0)
    r65 = TEAMS["donk666"][5] / TEAMS["donk666"][4]
    m6 = m5 * r65 * (n5 / 8192.0)
    print(f"  m(c4) ~ {m4:.0f}, m(c3) ~ {m3:.0f}, m(c6) ~ {m6:.0f}"
          f"  (from donk ratios x n, with m5=5100)")


def q4():
    line()
    print("Q4  binary table, criterion entry_total <= 1.977 us")
    line()
    print(f"{'cell':<5}{'ours':>9}{'donk':>9}{'d_donk':>9}{'d_tbest':>9}"
          f"{'<=1.977?':>10}{'<=1.620?':>10}")
    for i, c in enumerate(CELLS):
        o = TEAMS["ours"][i]
        d1 = o - TEAMS["donk666"][i]
        d2 = o - TBEST[i]
        print(f"{c:<5}{o:>9.3f}{TEAMS['donk666'][i]:>9.3f}{d1:>9.3f}{d2:>9.3f}"
              f"{('ENTRY' if d1 <= ENTRY else 'ALGO'):>10}"
              f"{('ENTRY' if d1 <= 1.620 else 'ALGO'):>10}")
    print(f"entry total = {ENTRY:.3f}; closure-consistent = {6.890-FLOOR-BODY1:.3f}")


def q5():
    line()
    print("Q5  preregistration: four steps ratio -> /0.405465 -> +1 -> 100/")
    line()
    cur = {c: score(TEAMS["ours"][i], TBEST[i]) for i, c in enumerate(CELLS)}
    cur_avg = sum(cur.values()) / 8
    print(f"current scores: " + " ".join(f"{c}={cur[c]:.2f}" for c in CELLS))
    print(f"current mean = {cur_avg:.3f}")
    print()
    items = [
        ("c4+c5", {"c4": 163.0, "c5": 121.0}),
        ("us-entry", {"c1": 5.913, "c2": 6.120, "c7": 6.080, "c8": 5.840}),
        ("c6", {"c6": 104.0}),
    ]
    for name, tg in items:
        dsum = 0.0
        print(f"[{name}]")
        for c, t in tg.items():
            i = CELLS.index(c)
            s = score(t, TBEST[i])
            d = s - cur[c]
            dsum += d
            print(f"   {c}: t={t:.3f} ratio={t/TBEST[i]:.4f} "
                  f"ln={math.log(t/TBEST[i]):.4f} /ln1.5={math.log(t/TBEST[i])/LN15:.4f} "
                  f"+1={1+math.log(t/TBEST[i])/LN15:.4f} -> {s:.2f} "
                  f"(was {cur[c]:.2f}, d={d:+.2f})")
        print(f"   per-cell sum d={dsum:+.2f} -> mean d={dsum/8:+.3f}")
        print()
    # alternative targets already computed in report head
    alt = {"c3": 45.1, "c1_zero_entry": 5.270, "c7_zero_entry": 5.270}
    for k, t in alt.items():
        c = k[:2]
        i = CELLS.index(c)
        s = score(t, TBEST[i])
        print(f"reference {k}: t={t:.3f} -> {s:.2f} (was {cur[c]:.2f}, d={s-cur[c]:+.2f},"
              f" mean {+(s-cur[c])/8:+.3f})")


def check(path):
    raw = open(path, "rb").read()
    txt = raw.decode("utf-8")
    crlf = raw.count(b"\r\n")
    ctrl = [c for c in txt if ord(c) < 0x20 and c not in "\n\t"]
    bad = txt.count("\ufffd")
    print(f"bytes={len(raw)} chars={len(txt)} crlf={crlf} "
          f"ctrl={len(ctrl)} ufffd={bad}")
    ok = crlf == 0 and not ctrl and bad == 0 and raw.endswith(b"\n")
    print("SELF-CHECK:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--check":
        sys.exit(check(sys.argv[2]))
    q1()
    q1_scores()
    ratios()
    bands()
    q2()
    q4()
    q5()
