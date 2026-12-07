import sys
sys.path.insert(0, "tools")
import cannjudge as cj

SID = "6b1597b185ad43bbe0650608"
BASE = [52.644, 15.110, 4453.866, 134184.254, 105833.945, 3426.248, 88.132, 18.017]
BITS = [
    (1, "b0 isSeg"),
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
res = r.get("result") or []
U = 72.73
for i in range(8):
    t = res[i]["time"]
    d = t - BASE[i]
    w = d / U
    p = round(w) - 128
    got = [name for b, name in BITS if p >= 0 and (p & b)]
    print(f"c{i+1}: t={t:10.3f} base={BASE[i]:10.3f} delta={d:10.3f} w={w:7.2f} p={p:4d} bits={got}")
