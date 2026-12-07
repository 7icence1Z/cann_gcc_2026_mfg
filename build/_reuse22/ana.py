# -*- coding: utf-8 -*-
"""ana.py —— 把 driver_r 的 stdout 解析成"冷/热/换地址/换 shape"对照表。

    python -X utf8 -B build/_reuse22/ana.py [last_run.txt|path]

口径：wall_sync = 从发起 aclnnRadius 到 aclrtSynchronizeStream 返回的墙钟（含 host 发射）；
      dev = event 区间（device 侧）。两者都打，别混用。
"""
import pathlib
import re
import sys
import statistics as st

ROOT = pathlib.Path(__file__).resolve().parents[2]
HERE = ROOT / "build" / "_reuse22"

PH = re.compile(
    r"PHASE (\S+) k=(-?\d+) rc=(-?\d+) wall_nosync=([\d.]+) sync_only=([\d.]+) "
    r"wall_sync=([\d.]+) dev=([\d.]+)")
ORDER = ["A_cold_x1_o1", "B_warm_x1_o1", "C_newin_x2_o1", "C_restore",
         "Cproof_perturbed_x", "D_newout_x2_o2", "E_revisit_x1_o1",
         "F_newshape_n2", "G_backshape_n1"]


def main(argv):
    p = pathlib.Path(argv[0]) if argv else HERE / "last_run.txt"
    txt = p.read_text(encoding="utf-8", errors="replace")
    rows, order = {}, []
    for m in PH.finditer(txt):
        name, k = m.group(1), int(m.group(2))
        rec = dict(k=k, rc=int(m.group(3)), wn=float(m.group(4)),
                   sy=float(m.group(5)), ws=float(m.group(6)), dev=float(m.group(7)))
        if name not in rows:
            rows[name] = []
            order.append(name)
        rows[name].append(rec)
    for line in txt.splitlines():
        if line.startswith(("VERIFY", "ADDRPROOF", "WS ", "DEV ", "WARMSUM", "WARMPICK",
                            "shape ", "LIB ", "VARIANT", "g++", "kernel md5", "-----", "DONE")):
            print(line)
    print()
    hdr = "%-20s %3s %10s %10s %10s %9s %9s %9s %6s" % (
        "phase", "n", "call1_wall", "med_wall", "min_wall", "med_dev", "call1_dev", "d(call1-med)", "rc")
    print(hdr)
    print("-" * len(hdr))
    for name in [n for n in ORDER if n in rows] + [n for n in order if n not in ORDER]:
        rs = rows[name]
        walls = [r["ws"] for r in rs[1:]] or [r["ws"] for r in rs]
        devs = [r["dev"] for r in rs[1:]] or [r["dev"] for r in rs]
        med = st.median(walls)
        print("%-20s %3d %10.3f %10.3f %10.3f %9.3f %9.3f %9.3f %6d" % (
            name, len(rs), rs[0]["ws"], med, min(walls),
            st.median(devs), rs[0]["dev"], rs[0]["ws"] - med, rs[0]["rc"]))
    print()
    # 关键对照
    try:
        cold = rows["A_cold_x1_o1"][0]["ws"]
        warm = [r["ws"] for r in rows["B_warm_x1_o1"]]
        med = st.median(warm)
        print("COLD-vs-WARM : cold_call1=%.3f  warm_med=%.3f  warm_min=%.3f  delta=%.3f us"
              % (cold, med, min(warm), cold - med))
        for tag in ("C_newin_x2_o1", "D_newout_x2_o2", "E_revisit_x1_o1", "F_newshape_n2", "G_backshape_n1"):
            if tag in rows:
                r0 = rows[tag][0]["ws"]
                rest = st.median([r["ws"] for r in rows[tag][1:]]) if len(rows[tag]) > 1 else float("nan")
                print("FIRST-in-phase: %-18s call1=%.3f  rest_med=%.3f  delta=%.3f" % (tag, r0, rest, r0 - rest))
        print("\n注：单次调用噪声 ±5~9 µs（PORTAL_STATE §4.12①），结论只看 >10 µs 的差。")
    except KeyError:
        pass
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
