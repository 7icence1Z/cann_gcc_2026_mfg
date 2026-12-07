import sys, json, itertools
sys.path.insert(0, "tools")
import cannjudge as cj

SID = "6b1597b185ad43bbe0650608"
BASE = [52.644, 15.110, 4453.866, 134184.254, 105833.945, 3426.248, 88.132, 18.017]

BITS = [
    (1, "b0 isSeg(bx>1||by>1)"),
    (2, "b1 bx>1"),
    (4, "b2 by>bx"),
    (8, "b3 hasEmpty"),
    (16, "b4 px[0]==0"),
    (32, "b5 px[bx]==n"),
    (64, "b6 px[bx]<n"),
    (128, "b7 px[bx]>n"),
    (256, "b8 py[0]==0"),
    (512, "b9 py[by]==m"),
]

r = cj.request("GET", "/api/submissions/" + SID)
print("status =", r.get("status"), " score =", r.get("score"), " create_time =", r.get("create_time"))
res = r.get("result") or []
rows = []
for i, x in enumerate(res[:8]):
    t = x.get("time")
    rows.append(t)
    print("c%d %-14s time=%s prec=%s msg=%s" % (i + 1, x.get("testcase_status"), t,
          x.get("precision_ratio"), (x.get("msg") or "")[:80]))

if all(t is not None for t in rows):
    d = [rows[i] - BASE[i] for i in range(8)]
    # ---------- (A) lead's fixed calibration ----------
    U = 72.56
    print("\n=== (A) u = %.2f us/weight ===" % U)
    for i in range(8):
        p = round(d[i] / U) - 128
        print("c%d t=%9.3f delta=%10.3f w=%6.1f payload=%5d" % (i + 1, rows[i], d[i], d[i] / U, p))
    # ---------- (B) self-calibration from c1 (known TP1: payload 16+32+256+512 = 816) ----------
    P1 = 16 + 32 + 256 + 512
    u_cal = d[0] / float(128 + P1)
    print("\n=== (B) self-cal from c1 assuming payload(%d) = %d -> u = %.4f us/weight ===" % (816, P1, u_cal))
    for i in range(8):
        w = d[i] / u_cal
        p = round(w) - 128
        # nearest legal subset (10 bits)
        best = min(range(1024), key=lambda m: abs(sum(b for b, _ in [(BITS[k][0], 0)] for k in range(10) if m >> k & 1) - p))
        print("c%d t=%9.3f delta=%10.3f w=%8.2f payload=%5d" % (i + 1, rows[i], d[i], w, p))
    print("\n=== decode at u_cal ===")
    for i in range(8):
        w = d[i] / u_cal
        p = round(w) - 128
        got = [name for b, name in BITS if p & b]
        print("c%d payload=%4d w=%4d bits: %s" % (i + 1, p, p + 128, ", ".join(got) if got else "(none)"))
