import math

P = r"D:\cann_gcc_2026_mfg\build\cb01\cliff\BOXINDEX.md"
b = open(P, "rb").read()
t = b.decode("utf-8")
print("bytes", len(b), "lines", t.count("\n"))
print("CRLF", t.count("\r\n"), "bare CR", t.count("\r") - t.count("\r\n"))
print("ctrl", [hex(ord(c)) for c in t if ord(c) < 0x20 and c not in "\n\t"])
print("replacement", t.count("\ufffd"), "endsNL", t.endswith("\n"))
print("tabs", t.count("\t"))

OK = True
def chk(name, got, want, tol=0.02):
    global OK
    good = abs(got - want) <= tol * max(1.0, abs(want))
    if not good: OK = False
    print(("  OK " if good else "  XX ") + f"{name}: got {got:.4g} want {want:.4g}")

assert 170*1024+6144+512*4 == 182272
chk("UB free", 192512 - 182272, 10240, 0)

c5slab, qc4, qc5 = 7532.0, 25757/40, 5120/40
chk("c5 dma", 2048*3*2/32, 384, 0)
p = (c5slab - 384) / (3*2048)
chk("p_Gather", p, 1.163, 0.005)
c4slab = 2048*2*4/32 + 2*2048*p
chk("c4 slab", c4slab, 5270, 0.002)

c4load, c5load = (26+20)*c4slab, (3+30)*c5slab
chk("c4 load/q", c4load/qc4, 377, 0.003)
chk("c5 load/q", c5load/qc5, 1942, 0.002)
chk("c4 Rows q", 26*c4slab/qc4, 213, 0.01)
chk("c4 Group q", 20*c4slab/qc4, 164, 0.01)
body4, body5 = 1635, 3769
chk("c4 frac%", c4load/qc4/body4*100, 23.1, 0.01)
chk("c5 frac%", c5load/qc5/body5*100, 51.5, 0.005)
r4, r5 = 1635*(94.263/585.741), 121504/128
chk("rival c4", r4, 263, 0.005); chk("rival c5", r5, 949, 0.005)
chk("ineq c4", (c4load/qc4)/r4, 1.43, 0.01)
chk("ineq c5", (c5load/qc5)/r5, 2.05, 0.005)

b5 = 1536/2048*c5slab + 1536*3*4/32 + 128/2048*c5slab + 128*3*4/32
b4 = 512/2048*c4slab + 512*2*4/32 + 644/2048*c4slab + 644*2*4/32
chk("S1 build c5 core", b5, 6745, 0.003); chk("S1 build c5 /q", b5/qc5, 52.7, 0.01)
chk("S1 build c4 core", b4, 3264, 0.003); chk("S1 build c4 /q", b4/qc4, 5.1, 0.02)
new5, new4 = 33*2048*3*4/32, 46*2048*2*4/32
chk("S1 load c5 /q", new5/qc5, 198, 0.002); chk("S1 load c4 /q", new4/qc4, 36.6, 0.01)
s15 = body5 - c5load/qc5 + new5/qc5 + b5/qc5
s14 = body4 - c4load/qc4 + new4/qc4 + b4/qc4
chk("S1 c5", s15, 2078, 0.002); chk("S1 c4", s14, 1300, 0.002)
chk("S1 c5 x", body5/s15, 1.81, 0.005); chk("S1 c4 x", body4/s14, 1.26, 0.005)

# S2 build
S2_5 = {"H1": 6225+4800+6300+672+3606, "H2": 6225+34800+45600+672+3606}
S2_4 = {"H1": 1446+3200+4200+672+3606, "H2": 1446+23200+24200+672+3606}
for k in ("H1","H2"):
    chk(f"S2buildc5{k}", S2_5[k]/qc5, {"H1":169,"H2":710}[k], 0.01)
    chk(f"S2buildc4{k}", S2_4[k]/qc4, {"H1":20.4,"H2":82.5}[k], 0.01)

# S2 totals, SAME delta method for both H  (consistent accounting)
s2_5 = {"H1": body5 - c5load/qc5 + 6 + S2_5["H1"]/qc5 - (168-5.6) - (82-2.7),
        "H2": body5 - c5load/qc5 + 6 + S2_5["H2"]/qc5 - (168-5.6) - (1020-34)}
s2_4 = {"H1": body4 - c4load/qc4 + 3.2 + S2_4["H1"]/qc4 - (22.3-2.2) - (8.2-0.8),
        "H2": body4 - c4load/qc4 + 3.2 + S2_4["H2"]/qc4 - (22.3-2.2) - (101.4-10.1)}
chk("S2 c5 H1", s2_5["H1"], 1760, 0.01)
chk("S2 c5 H2", s2_5["H2"], 1395, 0.01)
chk("S2 c4 H1", s2_4["H1"], 1254, 0.01)
chk("S2 c4 H2", s2_4["H2"], 1232, 0.01)
chk("S2 x c5 H1", body5/s2_5["H1"], 2.14, 0.01)
chk("S2 x c5 H2", body5/s2_5["H2"], 2.70, 0.01)
chk("S2 x c4 H1", body4/s2_4["H1"], 1.30, 0.01)
chk("S2 x c4 H2", body4/s2_4["H2"], 1.33, 0.01)
for k, w in (("H1", 2660), ("H2", 2295)):
    chk(f"S2+order c5 {k}", s2_5[k]+900, w, 0.01)
chk("S2+order c4", s2_4["H1"]+900, 2154, 0.01)
chk("S2+order c4 x", body4/(s2_4["H1"]+900), 0.76, 0.01)
chk("S2+order c5 H1 x", body5/(s2_5["H1"]+900), 1.42, 0.01)
chk("S2+order c5 H2 x", body5/(s2_5["H2"]+900), 1.64, 0.01)
# advantage of S2 over S1 vs the 900 cost
chk("S2 adv H2", s15-s2_5["H2"], 683, 0.01)
chk("S2 adv H1", s15-s2_5["H1"], 318, 0.01)

# c4 residual
chk("c4 res H2", body4 - c4load/qc4 - 22.3 - 101.4 - 511, 623, 0.03)
chk("c4 res H1", body4 - c4load/qc4 - 22.3 - 8.2 - 511, 717, 0.03)

# H fork
for h, pr in (("H1", 88), ("H2", 1088)):
    X = 4*30*pr/qc5
    res = body5 - c5load/qc5 - 168 - 511 - X
    print(f"  {h}: compaction {X:.0f}, residual {res:.0f} ({res/body5*100:.1f}%)")
chk("H1 compaction", 4*30*88/qc5, 82, 0.02)
chk("H2 compaction", 4*30*1088/qc5, 1020, 0.02)
chk("H1 residual", body5 - c5load/qc5 - 168 - 511 - 82, 1066, 0.01)
chk("H2 residual", body5 - c5load/qc5 - 168 - 511 - 1020, 128, 0.02)

# write bandwidth
c5w, c4w = 61440*3*4 + 5120*3*4, 20480*2*4 + 25757*2*4
out5, out4 = 5120*64*2*8, 25757*64*2*8
chk("c5 copy KB", c5w/1024, 780, 0.005)
chk("c5 frac%", c5w/out5*100, 15.2, 0.01)
chk("c4 frac%", c4w/out4*100, 1.40, 0.01)
chk("c5 write/q", c5w/40/32/qc5, 4.9, 0.01)
chk("c4 write/q", c4w/40/32/qc4, 0.45, 0.02)
chk("c5 overlap redo", 0.152*body5, 573, 0.02)

# scores: ratio -> /ln1.5 -> +1 -> 100/
L = math.log(1.5); sc = lambda r: 100.0/(1.0+math.log(r)/L)
d4, d5 = sc(s14/r4)-sc(body4/r4), sc(s15/r5)-sc(body5/r5)
print(f"  c4 {sc(body4/r4):.2f} -> {sc(s14/r4):.2f} d={d4:+.2f} => {d4/8:+.3f}")
print(f"  c5 {sc(body5/r5):.2f} -> {sc(s15/r5):.2f} d={d5:+.2f} => {d5/8:+.3f}")
print(f"  sum {d4/8+d5/8:+.3f}")
chk("c4 均分", d4/8, 0.26, 0.02); chk("c5 均分", d5/8, 1.42, 0.01)
print(f"  c4 S2+order score {sc((s2_4['H1']+900)/r4):.1f} vs base {sc(body4/r4):.1f}")
chk("c4 S2+order score", sc((s2_4["H1"]+900)/r4), 16.2, 0.02)

# sensitivities
chk("c5 if 8B/cycle", body5/(body5 - c5load/qc5 + 792 + b5/qc5), 1.41, 0.01)
chk("c5 if 16B/cycle", body5/(body5 - c5load/qc5 + 396 + b5/qc5), 1.66, 0.01)
chk("4flush contradiction", 4*511 + c5load/qc5, 3986, 0.002)
chk("c5 if slab -15%", body5/(body5 - 0.85*c5load/qc5 + 0.85*new5/qc5 + 0.85*b5/qc5), 1.62, 0.02)
# withdrawn numbers may only appear inside an explicit retraction
for bad in ("83.7", "1 027", "1 444", "1 927", "2 344", "26 624"):
    for ln in t.split("\n"):
        if bad in ln and not any(w in ln for w in ("错", "作废", "第一版", "不是")):
            print("  XX stale token in un-retracted line:", bad, "|", ln.strip()[:80]); OK = False

print("\nALL ARITH", "OK" if OK else "MISMATCH")
