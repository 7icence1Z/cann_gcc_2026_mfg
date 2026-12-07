# -*- coding: utf-8 -*-
"""把探针内核里 **RadiusQGridCsr 函数体内**的每个门改成「写诊断码 + return true」，
用来一次编译定位臂被哪道闸拦住（只改本函数，别处同形的 `return false` 一律不碰 —— 19:5x 第一次就栽在这）。

码（写进 OUTBIN[0] = a.o0[0]；row0 的真数据 ≥0 或 -1 ⇒ 负码唯一）：
   -1 D!=2   -2 FP16   -3 bx!=1   -4 probe/bhead   -5 r<=0
   -6 n<2048 -7 kk越界  -8 nq越界  -9 nq*kk>SLOTCAP  -10 bboxNaN
  -11 nx<32 -12 NC<9nq -13 wEnd>188K   -99 全闸通过、6 步跑完
"""
import pathlib
import sys

p = pathlib.Path(__file__).resolve().parent / "_probe" / "op_kernel" / "radius.cpp"
s = p.read_text(encoding="utf-8", newline="")

# 只在 RadiusQGridCsr 定义处之后动手
k = s.index("RadiusQGridCsr(")
head, tail = s[:k], s[k:]

anchor = "    __gm__ float *xgp = reinterpret_cast<__gm__ float *>(a.x);"
if anchor not in tail:
    sys.exit("锚点不在函数体内")
tail = tail.replace(anchor, anchor + "\n    __gm__ int64_t *pmk0 = reinterpret_cast<__gm__ int64_t *>(a.o0);  // PROBE 诊断码通道", 1)

subs = [
    ("if (DD != 2) { return false; }",
     "if (DD != 2) { pmk0[0] = (int64_t)-1; return true; }"),
    ("if (FP16) { return false; }",
     "if (FP16) { pmk0[0] = (int64_t)-2; return true; }"),
    ("if (a.bx != 1) { return false; }",
     "if (a.bx != 1) { pmk0[0] = (int64_t)-3; return true; }"),
    ("if (a.probe || a.bhead) { return false; }",
     "if (a.probe || a.bhead) { pmk0[0] = (int64_t)-4; return true; }"),
    ("if (!(a.r > 0.0f) || !(a.r2 > 0.0f)) { return false; }",
     "if (!(a.r > 0.0f) || !(a.r2 > 0.0f)) { pmk0[0] = (int64_t)-5; return true; }"),
    ("if (n < 2048) { return false; }",
     "if (n < 2048) { pmk0[0] = (int64_t)-6; return true; }"),
    ("if (kk < 4 || kk > 256) { return false; }",
     "if (kk < 4 || kk > 256) { pmk0[0] = (int64_t)-7; return true; }"),
    ("if (nq < 32 || nq > QG_QMAX) { return false; }",
     "if (nq < 32 || nq > QG_QMAX) { pmk0[0] = (int64_t)-8; return true; }"),
    ("if (nq * kk > QG_SLOTCAP) { return false; }",
     "if (nq * kk > QG_SLOTCAP) { pmk0[0] = (int64_t)-9; return true; }"),
    ("if (!(mx0 >= mn0) || !(mx1 >= mn1)) { return false; }",
     "if (!(mx0 >= mn0) || !(mx1 >= mn1)) { pmk0[0] = (int64_t)-10; return true; }"),
    ("if (nx < 32) { return false; }",
     "if (nx < 32) { pmk0[0] = (int64_t)-11; return true; }"),
    ("if (NC < 9 * nq) { return false; }",
     "if (NC < 9 * nq) { pmk0[0] = (int64_t)-12; return true; }"),
    ("if (wEnd > (188u * 1024u)) { return false; }",
     "if (wEnd > (188u * 1024u)) { pmk0[0] = (int64_t)-13; return true; }"),
]
for a, b in subs:
    if a not in tail:
        sys.exit("函数体内找不到：%s" % a)
    tail = tail.replace(a, b, 1)

p.write_text(head + tail, encoding="utf-8", newline="")
print("done, %d bytes" % len((head + tail).encode("utf-8")))
