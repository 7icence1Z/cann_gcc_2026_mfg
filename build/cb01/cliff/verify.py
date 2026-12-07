# -*- coding: utf-8 -*-
import pathlib

p = pathlib.Path("build/cb01/cliff/REPORT.md")
b = p.read_bytes()
t = b.decode("utf-8")
print("bytes", len(b), "CRLF", b.count(b"\r\n"), "LF-lines", b.count(b"\n"))
bad = [(i, hex(ord(c))) for i, c in enumerate(t) if ord(c) < 0x20 and c not in "\n\t"]
print("ctrl", bad[:5])

f = 1.803e9
NMS = 1e-6


def t0(B):
    return 3.466 + 0.0812 * (B - 1)


def cyc(t_us, m, B=40):
    return (t_us - t0(B)) * NMS * f * B / m


def dense(m, n, rho, B=40):
    return t0(B) + m * n * rho / (f * B) / NMS


c4L = cyc(85.356, 25757)
c4O = cyc(585.741, 25757)
c5L = cyc(67.681, 5148)
c5O = cyc(262.725, 5148)
c3 = cyc(34.610, 1250)
print("c4 leader %.1f  pairs@.094 %d @.156 %d  (n=20480: %.1f%% / %.1f%%)"
      % (c4L, c4L / .094, c4L / .156, 100 * c4L / .094 / 20480, 100 * c4L / .156 / 20480))
print("c4 ours   %.1f   ratio %.2f" % (c4O, c4O / c4L))
print("c5 leader %.1f  pairs@.094 %d @.156 %d  (n=61440: %.1f%% / %.1f%%)"
      % (c5L, c5L / .094, c5L / .156, 100 * c5L / .094 / 61440, 100 * c5L / .156 / 61440))
print("c5 ours   %.1f   ratio %.2f" % (c5O, c5O / c5L))
print("c3 %.1f  rho@16385 %.4f  rho@20480 %.4f" % (c3, c3 / 16385, c3 / 20480))
print("c3 dense@.094: n=16385 %.2f us, n=20480 %.2f us" % (dense(1250, 16385, .094), dense(1250, 20480, .094)))
print("c4 dense@.094 %.1f us, @.156 %.1f us" % (dense(25757, 20480, .094), dense(25757, 20480, .156)))
print("c5 dense@.094 %.1f us" % dense(5148, 61440, .094))
print("ours marginal/cand c5 = %.3f ; ratio to .094 = %.1f ; to .156 = %.1f"
      % (1014 / 1059, (1014 / 1059) / .094, (1014 / 1059) / .156))
print("F(c4)=1358 vs leader 220 -> %.1fx" % (1358 / c4L))
print("tile est: 367+39+539/8 = %.1f  ; +112/8=14 -> %.1f" % (367 + 39 + 539 / 8, 367 + 39 + 539 / 8 + 14))
print("c4 est us at 630 cycle/query: %.1f" % (t0(40) + 630 * 25757 / (f * 40) / NMS))
print("c4 est us at 550:", round(t0(40) + 550 * 25757 / (f * 40) / NMS, 1))
print("c5 est us at 1900 cycle/query: %.1f" % (t0(40) + 1900 * 5148 / (f * 40) / NMS))
