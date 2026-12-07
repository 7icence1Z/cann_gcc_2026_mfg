# -*- coding: utf-8 -*-
"""[v1650-c3nb2k] 本地可算的三件事，纯算术、无 NPU：
  ① `RadiusGridScan` 的 UB 布局逐字节复算（ubEnd / wEnd）⇒ 判定 `bs`（攒批写端）开不开；
  ② `Gather` 字节偏移上限 vs 真机已证上限 2047*12 = 24564 B；
  ③ c3 形状（n=16384, m=1536, B=40, k=64）的每查询块访问次数与每核 nq/槽数。
  这不是实测：真机读数一律由 lead 发炮取得。本脚本只把 NOTES 里的三个数钉住。
"""
import hashlib
import os

PROJ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(PROJ, "ops", "radius", "v1650-c3nb2k")
GATHER_OFF_PROVEN = 2047 * 12          # v332 真机 8/8 跑过的最大 Gather 字节偏移
WSLOT = 4096
UB_GATE = 188 * 1024                   # radius.cpp L989 的静态闸
WCH = 2 * WSLOT * 8                    # oW0/oW1 两块 int64 攒批槽


def layout(nb, dd, fp16):
    """逐行镜像 radius.cpp L959-984（NRC_GM_PLANE=0）。返回 (ubEnd, wEnd, dict)。"""
    cur = 0
    lv_mk = (((nb // 8) + 32) + 31) // 32 * 32
    o_mk = cur
    cur = (cur + lv_mk + 63) & ~63
    slots = {}
    slots["oMK"] = o_mk
    slots["oC0"] = cur
    cur = (cur + nb * 4 + 63) & ~63
    slots["oC1"] = cur
    cur = (cur + nb * 4 + 63) & ~63
    slots["oC2"] = cur
    cur = (cur + (nb if dd == 3 else 1) * 4 + 63) & ~63
    slots["oD2"] = cur
    cur = (cur + nb * 4 + 63) & ~63
    slots["oTT"] = cur
    cur = (cur + nb * 4 + 63) & ~63
    slots["oIX"] = cur
    cur = (cur + nb * 4 + 63) & ~63
    slots["oIXB"] = cur
    cur = (cur + nb * 4 + 63) & ~63
    slots["oRAW"] = cur
    cur = (cur + nb * dd * 4 + 63) & ~63
    slots["oRAWH"] = cur
    cur = (cur + (nb * dd * 2 if fp16 else 0) + 63) & ~63
    for k in ("oQY0", "oQY1"):
        slots[k] = cur
        cur = (cur + 512 * 4 + 63) & ~63
    slots["oQY2"] = cur
    cur = (cur + (512 if dd == 3 else 1) * 4 + 63) & ~63
    slots["oQCT"] = cur
    cur = (cur + 512 * 4 + 63) & ~63
    slots["oQFL"] = cur
    cur = (cur + 512 * 4 + 63) & ~63
    ub_end = cur
    o_w0 = (ub_end + 63) & ~63
    w_end = o_w0 + WCH
    slots["LV_MK"] = lv_mk
    return ub_end, w_end, slots


def report(tag, nb, dd, fp16, n, nq, kk):
    ub_end, w_end, sl = layout(nb, dd, fp16)
    gate_ok = ub_end <= UB_GATE
    w_ok = w_end <= UB_GATE
    nslot = nq * kk
    bs = gate_ok and w_ok and nslot <= WSLOT
    off_max = (nb - 1) * dd * 4
    visits = (n + nb - 1) // nb
    print("  %-22s NB=%4d DD=%d fp16=%d  ubEnd=%7d (%5.1f KB)  wEnd=%7d  "
          "wOK=%-5s  bs=%-5s  GatherOffMax=%5d/%d %s  块访问=%d  槽=%d"
          % (tag, nb, dd, fp16, ub_end, ub_end / 1024.0, w_end, w_ok, bs,
             off_max, GATHER_OFF_PROVEN,
             "OK" if off_max <= GATHER_OFF_PROVEN else "越过", visits, nslot))
    return bs, off_max, visits


def main():
    print("== ① c3 形状（fp16 / DD=2 / n=16384 / m=1536 / B=40 / k=64 => nq=ceil(1536/40)=39）==")
    n, nq, kk = 16384, 39, 64
    base = report("v940 基线", 2048, 2, 1, n, nq, kk)
    mine = report("v1650 本包", 3008, 2, 1, n, nq, kk)
    v659 = report("v659/v663 (4096)", 4096, 2, 1, n, nq, kk)
    print()
    print("== ② 其它路径未被本包改动的证明（DD=3 保持 2048）==")
    for nb, dd, fp16, tag in ((2048, 3, 0, "c1/c2 fp32 DD=3"),
                              (2048, 3, 1, "c7/c8 fp16 DD=3"),
                              (512, 2, 0, "c6 fp32 DD=2 k<64")):
        report(tag, nb, dd, fp16, n, nq, kk)
    print()
    print("== ③ 结论数（写进 NOTES）==")
    print("  基线 bs=%s；本包 bs=%s；v659(4096) bs=%s  ⇒ 4096 那发 c3 +8.7%% 的最可能机制"
          % (base[0], mine[0], v659[0]))
    print("  块访问 %d -> %d（省 %d 次 GatherMask+V→S / 查询）"
          % (base[2], mine[2], base[2] - mine[2]))
    print("  Gather 偏移 %d <= 已证上限 %d（余量 %d B）"
          % (mine[1], GATHER_OFF_PROVEN, GATHER_OFF_PROVEN - mine[1]))
    print()
    print("== ④ 交付物体检 ==")
    total = 0
    for root, _dirs, files in os.walk(PKG):
        for fn in sorted(files):
            p = os.path.join(root, fn)
            rel = os.path.relpath(p, PKG).replace("\\", "/")
            b = open(p, "rb").read()
            total += len(b)
            print("  %-28s %7d B  md5 %s  CRLF=%d"
                  % (rel, len(b), hashlib.md5(b).hexdigest().upper(),
                     b.count(b"\r\n")))
    print("  合计 %d B（源码 < 390 KB：%s）" % (total, total < 390 * 1024))


if __name__ == "__main__":
    main()
