# -*- coding: utf-8 -*-
"""ms_probe 拟合器：读 data.tsv（真机读数），复算逐夹具残差，并反解判题机 c4/c5/c6 的形状。

    python -X utf8 -B build/ms_probe/fit_msp.py [bnAIV]

模型（系数全部由两点/三点差分标定，见 REPORT.md §3.3）：

    T(us) = E + (m/bn) * [ F0 + 35.5*K + 35*hits + nb_avg*(P + NB*c) ] / 1900

  E = 10.3 us（每次启动）      F0 = 120 cycle（每查询标量）
  35.5 cycle/槽（GM 双写）      35 cycle/次（命中额外的 UB 标量读出）
  P = 230 cycle（每 (块,查询) 固定）   c = 0.174 cycle/点对（fp32 D=2）；0.295（fp16 D=3）
"""
import pathlib
import sys

NB_DEF = 2048      # GrdChunk<DD>::NB
NB_C6 = 512        # (DD==2 && !FP16 && k<64)
F0, WSLOT_C, HIT_C, P, C_PT, C_PT_H3 = 120.0, 35.5, 35.0, 230.0, 0.174, 0.295
E_US = 10.3
CLK = 1.9e9


def load():
    rows = []
    for ln in (pathlib.Path(__file__).parent / "data.tsv").read_text(encoding="utf-8").splitlines()[1:]:
        f = ln.split("\t")
        if len(f) < 12:
            continue
        rows.append(dict(tag=f[0], m=int(f[1]), K=int(f[2]), n=int(f[3]), D=int(f[4]), dt=f[5],
                         r=float(f[6]), blocks=int(f[7]), nbavg=float(f[8]), t=float(f[9]),
                         ver=f[10], slots=int(f[11])))
    return rows


def nb_of(rw):
    return NB_C6 if (rw["D"] == 2 and rw["dt"] == "fp32" and rw["K"] < 64) else NB_DEF


def predict(rw, bn):
    nb = nb_of(rw)
    c = C_PT_H3 if rw["dt"] == "fp16" else C_PT
    hits = rw["slots"] / float(rw["m"])
    F = F0 + WSLOT_C * rw["K"] + HIT_C * hits
    # data.tsv 的 blocks_avg 是按 NB=2048 的块数；NB=512 时块数 ×4，但每块只有 512 点
    nblk = rw["nbavg"] * (NB_DEF / float(nb))
    return E_US + (rw["m"] / bn) * (F + nblk * (P + nb * c)) / 1900.0


def main(argv):
    bn = float(argv[0]) if argv else 40.0
    rows = load()
    print("=== 逐夹具残差（模型 vs 真机 median，bnAIV=%.0f）===" % bn)
    print("%-6s %6s %5s %6s %2s %5s %9s %10s %9s %8s" % ("tag", "m", "K", "n", "D", "dt", "blocks/q", "hits/q", "pred_us", "err"))
    worst = 0.0
    for rw in rows:
        pred = predict(rw, bn)
        e = 100.0 * (pred / rw["t"] - 1.0)
        worst = max(worst, abs(e))
        print("%-6s %6d %5d %6d %2d %5s %9.3f %10.1f %9.1f %+7.1f%%"
              % (rw["tag"], rw["m"], rw["K"], rw["n"], rw["D"], rw["dt"], rw["nbavg"],
                 rw["slots"] / float(rw["m"]), pred, e))
    print("  max |err| = %.1f%%" % worst)

    F64 = F0 + WSLOT_C * 64 + HIT_C * 64
    blk = P + NB_DEF * C_PT
    print("\n=== 反解判题机（每查询成本 = F(64)+%d*%.0f = %.0f cycle；每核 cycle = us*1e-6*1.9e9）===" % (8, blk, F64 + 8 * blk))
    for name, us, F, B, nbk in (("c4 (K=64,NB=2048)", 1332.0, F64, blk, 8),
                                ("c5 (fp16 D=3, 28 块上限)", 929.0, F64, P + NB_DEF * C_PT_H3, 28),
                                ("c6 (K<64,NB=512)", 421.6, F0 + WSLOT_C * 32 + HIT_C * 32, P + NB_C6 * C_PT, 8)):
        cyc = (us - E_US) * 1e-6 * CLK
        print("%-26s %7.1f us -> 每核 %10.0f cycle" % (name, us, cyc))
        for nbf in (1.0, 0.5, 1.0 if nbk == 8 else 1.0):
            pass
        full = F + nbk * B
        print("    全扫 %2d 块: 每查询 %7.0f cycle => m = %.0f（每核 %.0f 条查询）"
              % (nbk, full, bn * cyc / full, cyc / full))
        half = F + nbk * 0.5 * B
        print("    扫半 %2d 块: 每查询 %7.0f cycle => m = %.0f" % (nbk, half, bn * cyc / half))
    print("\n  c4 若真取 m=4096：模型给 %.0f us，判题机 1332 us = 它的 %.2fx（=> m 必须远大于 4096）"
          % (E_US + (4096.0 / bn) * (F64 + 8 * blk) / 1900.0,
             1332.0 / (E_US + (4096.0 / bn) * (F64 + 8 * blk) / 1900.0)))

    print("\n=== 暴力向量化的算术硬底（6 条指令 / 64 fp32 lane = 0.109 cycle/点对）===")
    for pairs, tag in ((6.71e7, "m=4096, n=16384"), (1.75e8, "m~10700, n=16384")):
        us = pairs * 0.109 / bn / CLK * 1e6
        print("  %-20s %11.3e 对 -> %7.1f us   vs tbest 94.302 us = %.2fx" % (tag, pairs, us, us / 94.302))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
