# -*- coding: utf-8 -*-
"""GROUPW.md 自检：算术 + 编码 + 反证语境。用法: python -B build/cb01/cliff/_chk_groupw.py"""
import io
import math
import sys

P = "build/cb01/cliff/GROUPW.md"
raw = io.open(P, "rb").read()
txt = raw.decode("utf-8")
lines = txt.split("\n")

bad = []
def chk(name, cond, extra=""):
    print(("ok    " if cond else "FAIL  ") + name.ljust(44) + str(extra))
    if not cond:
        bad.append(name)

# ---------- 0. 编码 ----------
chk("CRLF == 0", raw.count(b"\r\n") == 0, raw.count(b"\r\n"))
chk("bare CR == 0", raw.count(b"\r") == 0, raw.count(b"\r"))
chk("ctrl chars == 0", [c for c in txt if ord(c) < 0x20 and c not in "\n\t"] == [])
chk("U+FFFD == 0", "\ufffd" not in txt)
chk("ends with one newline", txt.endswith("\n") and not txt.endswith("\n\n"))
print("      bytes=%d  lines=%d" % (len(raw), len(lines)))

# ---------- 1. c5 三个锚点 ----------
ANCH = (1772, 1561, 436)          # redund 转述：装载 / 精确 / 其余
chk("c5 3 段相加 = 3 769", sum(ANCH) == 3769, sum(ANCH))
chk("c5 占比 47.0%", abs(ANCH[0] / 3769 - 0.470) < 0.002, "%.3f" % (ANCH[0] / 3769))
chk("c5 占比 41.4%", abs(ANCH[1] / 3769 - 0.414) < 0.002, "%.3f" % (ANCH[1] / 3769))

# ---------- 2. Phase A 与 nq 无关：由 1 772 反解 P_slab ----------
P_SLAB = ANCH[0] * 128 / 30.0     # 1 组、30 个 slab、每核 128 查询
chk("P_slab(反解) ≈ 7 560", 7400 < P_SLAB < 7700, "%.1f" % P_SLAB)
chk("与 BOXINDEX 的 7 532 同量级", abs(P_SLAB - 7532) / 7532 < 0.01, "%.2f%%" % (100 * (P_SLAB - 7532) / 7532))

# ---------- 3. c5 总价(G) 表 ----------
def c5_total(G):
    g = int(math.ceil(128.0 / G))
    return ANCH[0] * g + ANCH[1] * G / 128.0 + ANCH[2]

for G, want in ((128, 3769), (96, 5151), (64, 4761), (32, 7914)):
    v = c5_total(G)
    chk("c5 G=%d -> %d" % (G, want), abs(v - want) < 1.5, "%.1f" % v)
chk("c5 G>=size 被夹住（等价）", min(512, 128) == min(256, 128) == 128, min(512, 128))

# ---------- 4. c4 总价：按"切几组" g 参数化 ----------
Q_C4 = 644            # 查询/核
P1   = 81.7           # 一个组扫一遍点 ⇒ 每查询价（= 163/2）
E1   = 954.0          # 整格一组的精确价（G=322 时 477 ⇒ E1 = 954）
ROWS = 46.0           # RadiusCellRows 查询侧（2 格 × 13 slab，32~60 的中值）
REST = 900.0

def c4_total_g(g):
    return P1 * g + E1 / g + ROWS + REST

def c4_total(G):
    return c4_total_g(int(math.ceil(Q_C4 / float(G))))

chk("c4 现状（g=2, G=322）≈ 1 586", abs(c4_total(322) - 1586) < 6, "%.0f" % c4_total(322))
best_g = min(range(1, 12), key=c4_total_g)
chk("c4 最优点 = 3 组", best_g == 3, "g=%d G=%d" % (best_g, int(math.ceil(644.0 / best_g))))
chk("c4 g=3 约 -4.9%", -5.5 < 100 * (c4_total_g(3) / c4_total_g(2) - 1) < -4.0,
    "%.1f%%" % (100 * (c4_total_g(3) / c4_total_g(2) - 1)))
chk("c4 g=4 约 -4.7%", -5.5 < 100 * (c4_total_g(4) / c4_total_g(2) - 1) < -4.0,
    "%.1f%%" % (100 * (c4_total_g(4) / c4_total_g(2) - 1)))
chk("c4 G=128（6 组）已归零", -1.0 < 100 * (c4_total(128) / c4_total(322) - 1) < 2.0,
    "%.1f%%" % (100 * (c4_total(128) / c4_total(322) - 1)))
chk("c4 G=64 变差 >15%", 100 * (c4_total(64) / c4_total(322) - 1) > 15,
    "%.1f%%" % (100 * (c4_total(64) / c4_total(322) - 1)))

# ---------- 5. sqrt 律 ----------
chk("g*(c5) = sqrt(1561/1772) ≈ 0.94", abs(math.sqrt(1561 / 1772.0) - 0.939) < 0.005,
    "%.3f" % math.sqrt(1561 / 1772.0))
chk("g*(c4) = sqrt(954/81.7) ≈ 3.42", abs(math.sqrt(954 / P1) - 3.42) < 0.05,
    "%.2f" % math.sqrt(954 / P1))
chk("g*(c5) < 1 ⇒ 不该切", math.sqrt(1561 / 1772.0) < 1.0)
chk("c4 比值对 2× 误差不敏感", 1.7 < math.sqrt(954 * 4 / P1) / 2 < 6.9,
    "g*∈[%.1f, %.1f]" % (math.sqrt(954 / 2 / P1), math.sqrt(954 * 2 / P1)))

# ---------- 6. 冗余率 = m/nc 的交叉验证 ----------
chk("4335/34 = 127.5", abs(4335 / 34.0 - 127.5) < 0.1, "%.2f" % (4335 / 34.0))
chk("m/nc(c5) = 5100/40 = 127.5", abs(5100 / 40.0 - 127.5) < 0.1, "%.2f" % (5100 / 40.0))
chk("→ 组宽 = 128 而非 512", abs(4335 / 34.0 - 128) < 1.0)
chk("c4 每核查询 644", int(math.ceil(25757 / 40.0)) == 644, int(math.ceil(25757 / 40.0)))

# ---------- 7. v1508 之后的最优点移动 ----------
P_SLAB_GM = P_SLAB - 3 * 2048 * 1.19 + 30    # 用 GatherMask 替掉 3 次 Gather
chk("P_slab(GatherMask) ≈ 280", 250 < P_SLAB_GM < 320, "%.0f" % P_SLAB_GM)
GRP = P_SLAB_GM * 30 / 128.0
chk("装载项 -> ~66", 55 < GRP < 80, "%.1f" % GRP)

def c5_gm(G):
    g = int(math.ceil(128.0 / G))
    return GRP * g + ANCH[1] * G / 128.0 + ANCH[2]

chk("v1508+G=128 -> ~2 062", abs(c5_gm(128) - 2062) < 12, "%.0f" % c5_gm(128))
chk("v1508+G=64  -> ~1 347", abs(c5_gm(64) - 1347) < 15, "%.0f" % c5_gm(64))
chk("v1508+G=32  -> ~1 088", abs(c5_gm(32) - 1088) < 18, "%.0f" % c5_gm(32))
chk("v1508 下 G* 移到 <=64", math.sqrt(ANCH[1] / GRP) < 64,
    "g*=%.1f 组 ⇒ G*=%d" % (math.sqrt(ANCH[1] / GRP), 128 // max(1, round(math.sqrt(ANCH[1] / GRP)))))

# ---------- 8. 均分口径（四步法，不许跳步） ----------
def score(t, tb):
    return 100.0 / (1.0 + math.log(t / tb) / math.log(1.5))

C4_TB = 94.263
c4_now = 655.416
ratio = c4_total_g(3) / c4_total_g(2)
d_case = score(c4_now * ratio, C4_TB) - score(c4_now, C4_TB)
d_avg = d_case / 8.0                       # 均分 = 8 格等权平均
chk("c4 单格增益 ≈ +0.38 分", 0.30 < d_case < 0.45, "%.3f" % d_case)
chk("c4 均分增益 ≈ +0.045", 0.035 < d_avg < 0.060, "%.3f" % d_avg)
chk("c4 每 1% = 0.009 均分",
    abs((score(c4_now * 0.99, C4_TB) - score(c4_now, C4_TB)) / 8.0 - 0.0102) < 0.003,
    "%.4f" % ((score(c4_now * 0.99, C4_TB) - score(c4_now, C4_TB)) / 8.0))
chk("+0.045 差 +0.5 门 11 倍", d_avg * 8 < 0.5)

# ---------- 9. 逐字锚点 ----------
for s in ("for (int first=0; first<size; first+=512)",
          "size-first<512 ? size-first : 512",
          "epoch+=65536",
          "d*512+q",
          "used >= u.packet",
          "al = (used+63)&~63",
          "u.packet", "capacity"):
    chk("含 '%s'" % s[:34], s in txt)
chk("L1760 / L1761 / L1757 都标了", all(k in txt for k in ("L1760", "L1761", "L1757")))

# ---------- 10. 不许出现"未归属残差"式的假配平 ----------
bad512 = [ln for ln in lines if "组宽 = 512" in ln or "组宽是 512" in ln]
chk("'组宽 = 512' 只出现在证伪语境",
    all(("证伪" in ln or "不是" in ln or "而非" in ln) for ln in bad512),
    "%d 行" % len(bad512))
chk("明确写了 size<512 时循环一轮", "恒只跑一轮" in txt or "恒一轮" in txt)
chk("c4 残差有存档标注", "623~717" in txt or "623–717" in txt)

print()
if bad:
    print("FAILED:", len(bad))
    for b in bad:
        print("  -", b)
    sys.exit(1)
print("ALL ARITH OK")
