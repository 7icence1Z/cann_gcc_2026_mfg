# -*- coding: utf-8 -*-
"""v560-tabonly 探针读数分析（device event 口径，唯一裁决口径）。

    python -X utf8 -B build/_entrysplit/an3.py <driver输出文件>

三臂（同一二进制，靠 n%4 选）：
    e2_4098 / e3_4098 / g3_4098   ENTRY   （造表前 return）
    t2_4096 / t3_4096 / t3_8192 / gt_4096   TABONLY（造表后 return）
    f2_4097 / f3_4097 / f3_8193 / gf_4097   FULL    （正常全核）

导出：
    表成本(NB=2048) = TABONLY(t3_4096) − ENTRY(e3_4098)
    表成本(NB=512)  = TABONLY(t2_4096) − ENTRY(e2_4098)
    每次 64 位写单价 = (表2048 − 表512) / 768
    每点扫描成本     = (FULL f3_8193 − FULL f3_4097) / 4096
    c1-like(m=75)   = gf_4097 − gt_4096（扫描+写端）  /  gt_4096 − g3_4098（表）
"""
import re
import statistics as st
import sys

ARM = {
    "h3_4099": "HOLLOW  D=3", "gh_4103": "HOLLOW  m=75",
    "e2_4098": "ENTRY   D=2", "e3_4098": "ENTRY   D=3", "g3_4098": "ENTRY   m=75",
    "t2_4096": "TABONLY D=2", "t3_4096": "TABONLY D=3", "t3_8192": "TABONLY D=3 n8k",
    "gt_4096": "TABONLY m=75",
    "f2_4097": "FULL    D=2", "f3_4097": "FULL    D=3", "f3_8193": "FULL    D=3 n8k",
    "gf_4097": "FULL    m=75",
}

re_evt = re.compile(r"^T_EVT\s+(\S+)\s+med=([\d.]+)\s+min=([\d.]+)")
re_ws = re.compile(r"^T_WSYNC\s+(\S+)\s+med=([\d.]+)\s+min=([\d.]+)")
re_enq = re.compile(r"^T_ENQ\s+(\S+)\s+enq_us=([\d.]+)\s+drain_us=([\d.]+)\s+thr_us=([\d.]+)")
re_rnd = re.compile(r"^ROUND\s+(\d+)")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    txt = open(sys.argv[1], "r", encoding="utf-8", errors="replace").read().splitlines()

    # rounds[k][tag] = dict
    rounds = []
    cur = {}
    for ln in txt:
        m = re_rnd.match(ln)
        if m:
            rounds.append(cur)
            cur = {}
            continue
        m = re_evt.match(ln)
        if m:
            cur.setdefault(m.group(1), {})["evt"] = float(m.group(2))
            cur[m.group(1)]["evtmin"] = float(m.group(3))
            continue
        m = re_ws.match(ln)
        if m:
            cur.setdefault(m.group(1), {})["ws"] = float(m.group(2))
            cur[m.group(1)]["wsmin"] = float(m.group(3))
            continue
        m = re_enq.match(ln)
        if m:
            cur.setdefault(m.group(1), {})["enq"] = float(m.group(2))
            cur[m.group(1)]["drain"] = float(m.group(3))
            cur[m.group(1)]["thr"] = float(m.group(4))
    if cur:
        rounds.append(cur)

    tags = [t for t in ARM if any(t in r for r in rounds)]
    if not tags:
        print("!! 没解析到任何 fixture，检查输出文件")
        return 1

    def agg(tag, key):
        vals = [r[tag][key] for r in rounds if tag in r and key in r[tag]]
        return st.median(vals) if vals else float("nan")

    print("== 逐 fixture（跨 %d 轮取中位；**EVT 是裁决口径**，WSYNC 只作主机侧参考）==" % len(rounds))
    print("%-9s %-15s %9s %9s %9s %9s %8s" %
          ("tag", "arm", "EVT_med", "EVT_min", "WSYNC", "drain", "enq"))
    for t in tags:
        print("%-9s %-15s %9.3f %9.3f %9.3f %9.3f %8.3f" %
              (t, ARM.get(t, "?"), agg(t, "evt"), agg(t, "evtmin"),
               agg(t, "ws"), agg(t, "drain"), agg(t, "enq")))

    E = lambda t: agg(t, "evt")
    print("\n== 导出（device event，µs）==")
    try:
        print("  第四档 HOLLOW（连 Init/tiling 解析都不做）:")
        print("    D=3 m=20 : %+.3f   （平台空核参考值 ≈13.3）" % E("h3_4099"))
        print("    m=75     : %+.3f" % E("gh_4103"))
        print("    ENTRY − HOLLOW = tiling DMA + Init/SetTiling 壳 :")
        print("      m=20   : %+.3f" % (E("e3_4098") - E("h3_4099")))
        print("      m=75   : %+.3f" % (E("g3_4098") - E("gh_4103")))
        tab2048 = E("t3_4096") - E("e3_4098")
        tab512 = E("t2_4096") - E("e2_4098")
        print("  表成本 NB=2048 (ntab=2048, 1024 次 64 位写): %+.3f" % tab2048)
        print("  表成本 NB=512  (ntab=512 , 256 次 64 位写): %+.3f" % tab512)
        print("  每次 64 位写单价 = (%+.3f − %+.3f)/768      : %+.4f µs/次  (=%+.2f ns)"
              % (tab2048, tab512, (tab2048 - tab512) / 768.0, (tab2048 - tab512) / 768.0 * 1000))
        print("  对照：n 变大但 ntab 已封顶 ⇒ t3_8192 − t3_4096 应≈0: %+.3f"
              % (E("t3_8192") - E("t3_4096")))
        print("  入口臂 D=2 vs D=3（应≈0，只差 UB 布局）: %+.3f" % (E("e3_4098") - E("e2_4098")))
        print("  扫描+写端 @n≈4096 (f3_4097 − t3_4096)    : %+.3f" % (E("f3_4097") - E("t3_4096")))
        scan_slope = (E("f3_8193") - E("f3_4097")) / 4096.0
        print("  每点扫描成本 = (f3_8193 − f3_4097)/4096  : %+.5f µs/点  (=%+.3f ns)"
              % (scan_slope, scan_slope * 1000))
        print("  c1-like m=75: 表 = gt_4096 − g3_4098     : %+.3f" % (E("gt_4096") - E("g3_4098")))
        print("  c1-like m=75: 扫描+写 = gf_4097 − gt_4096: %+.3f" % (E("gf_4097") - E("gt_4096")))
        print("  c1-like m=75 全活（对入口）              : %+.3f" % (E("gf_4097") - E("g3_4098")))
    except KeyError as e:
        print("  (缺 fixture %s，跳过导出)" % e)

    print("\n== 判据（预先写死）==")
    print("  TABONLY−ENTRY ≤2 µs  ⇒ 表线永久关闭（含 pretable）")
    print("  TABONLY−ENTRY ≥4 µs  ⇒ 才谈 DataCopyPad 跨步拆平面")
    return 0


if __name__ == "__main__":
    sys.exit(main())
