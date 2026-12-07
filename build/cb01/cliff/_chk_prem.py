# -*- coding: utf-8 -*-
"""PREMISES.md 自检：编码 + 常数 + sigma 表重算。"""
import math, sys, io
from pathlib import Path

P = Path(r"D:\cann_gcc_2026_mfg\build\cb01\cliff\PREMISES.md")
raw = P.read_bytes()
txt = raw.decode("utf-8")
ok = True
def chk(name, cond, extra=""):
    global ok
    if not cond:
        ok = False
        print("FAIL  %-42s %s" % (name, extra))
    else:
        print("ok    %-42s %s" % (name, extra))

# ---------- 1. 编码 ----------
chk("CRLF == 0", raw.count(b"\r\n") == 0, str(raw.count(b"\r\n")))
chk("bare CR == 0", raw.count(b"\r") == 0, str(raw.count(b"\r")))
ctrl = [c for c in txt if ord(c) < 0x20 and c not in "\n\t"]
chk("ctrl chars == 0", not ctrl, repr(ctrl[:5]))
chk("U+FFFD == 0", "\ufffd" not in txt)
chk("ends with one newline", txt.endswith("\n") and not txt.endswith("\n\n"))
print("      bytes=%d  lines=%d" % (len(raw), txt.count("\n")))

# ---------- 2. 常数 ----------
chk("out c5 = 16*m*k", 16*5100*64 == 5222400, str(16*5100*64))
chk("out c4 = 16*m*k", 16*25757*64 == 26375168, str(16*25757*64))
chk("c5 point copy", 61440*12 == 737280, str(61440*12))
chk("c5 periods", 61440//2048 == 30, str(61440//2048))
chk("pingpong 2 slab", 2*2048*12 == 49152, str(2*2048*12))
chk("row = k*8 (k=64)", 64*8 == 512)
chk("borrow rows(49152)", 49152//512 == 96, str(49152//512))
chk("borrow rows(24576)", 24576//512 == 48, str(24576//512))
chk("fp16 pp 24 576", 2*2048*6 == 24576, str(2*2048*6))
chk("stash 48 rows", 48*4 + 48*64*2 == 6336, str(48*4+48*64*2))
chk("stash 96 rows > free", 96*(4+128) == 12672 and 12672 > 10240, str(96*(4+128)))
chk("full copy rows", 737280//512 == 1440, str(737280//512))
chk("stash 1440 rows", 1440*(4+64*2) == 190080, str(1440*(4+64*2)))
chk("UB end", 170*1024+6144+512*4 == 182272, str(170*1024+6144+512*4))
chk("UB free", 192512-182272 == 10240, str(192512-182272))
chk("single slab region", 2048*12 == 24576 and 24576//512 == 48)
chk("4k-slab buffer", 4096*12 == 49152 and 49152//512 == 96)
chk("c5 periods", 61440//2048 == 30, str(61440//2048))
chk("c4 periods", 20480//1024 == 20, str(20480//1024))

# ---------- 3. sigma 表重算 ----------
CLK = 1803.0            # cycle / us  (1.803 GHz)
chk("lead 的 sigma 门 ≈ 3 400", 3300 < (266.638-209.9)*CLK/30 < 3500,
    "%.0f cycle" % ((266.638-209.9)*CLK/30))
chk("1.89 us/道", abs((266.638-209.9)/30 - 1.891) < 0.01, "%.3f us" % ((266.638-209.9)/30))
TB = {"c4": 94.263, "c5": 66.17}
CUR = {"c4": 585.741, "c5": 262.725}
def score(t, tb):
    return 100.0 / (1.0 + math.log(t/tb) / math.log(1.5))

# c5: 每核 128 查询, 每查询 2011 cycle, 建副本 6744, 栅栏 30*sigma
c5_fixed = 128*2011 + 6744
chk("c5 fixed cycles", c5_fixed == 264152, str(c5_fixed))
s0 = score(CUR["c5"], TB["c5"])
print("\n  sigma |  c5cyc |  c5us |  x    | d_avg_c5 | d_avg_c4 | total")
rows = []
for sig in (200, 500, 1803, 3606):
    cyc = c5_fixed + 30*sig
    us = cyc / CLK
    x = CUR["c5"] / us
    d5 = (score(us, TB["c5"]) - s0) / 8.0
    # c4: 644 查询 * 1266 + 1446 + 20*sigma (20 期)
    c4cyc = 644*1266 + 1446 + 20*sig
    c4us = c4cyc / CLK
    d4 = (score(c4us, TB["c4"]) - score(CUR["c4"], TB["c4"])) / 8.0
    rows.append((sig, cyc, us, x, d5, d4, d5+d4))
    print("  %6d | %7d | %6.1f | %.3f | %+8.2f | %+8.2f | %+8.2f" %
          (sig, cyc, us, x, d5, d4, d5+d4))
print("\n  c5 baseline score = %.2f (t=%.3f us, ratio %.3f)" % (s0, CUR["c5"], CUR["c5"]/TB["c5"]))
c4us0 = 644*1266 + 1446
print("  c4 sigma=0: %.1f us, ratio %.3f, score %.2f" %
      (c4us0/CLK, CUR["c4"]/(c4us0/CLK), score(c4us0/CLK, TB["c4"])))

# ---------- 4. 正文里必须出现的锚点 ----------
for must in ["(2, E)", "GRAPH_SUCCESS", "args_.o1 = args_.o0",
             "硬同步接口不支持该参数", "10 240", "6 336", "v1590-syncprobe",
             "KERNEL_TYPE_MIX_AIV_1_0", "ASCENDC_TPL_KERNEL_TYPE_SEL"]:
    chk("含 %r" % must, must in txt)
chk("outTail 只在作废语境", all(("作废" in l or "撤回" in l)
                                for l in txt.split("\n") if "outTail" in l))
chk("无 L2005 占位", "L2005" not in txt)
# 被撤回的数只许出现在"作废/撤回"语境行里
for bad in ["1.81×", "+1.68", "15.2 %", "15.2%"]:
    hits = [l for l in txt.split("\n") if bad in l]
    guarded = all(("作废" in l or "撤回" in l or "掉到" in l or "分母" in l) for l in hits)
    chk("撤回语境 %r" % bad, guarded, "%d 行" % len(hits))
print("\n%s" % ("ALL ARITH OK" if ok else "*** FAIL ***"))
sys.exit(0 if ok else 1)
