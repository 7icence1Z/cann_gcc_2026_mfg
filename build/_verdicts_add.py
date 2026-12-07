import io, math
P = r"build\VERDICTS_1204.md"
t = io.open(P, encoding="utf-8", newline="").read()
TB = [5.130, 4.460, 31.128, 80.106, 60.555, 31.061, 5.197, 4.660]
LN15 = math.log(1.5)
def mean(us):
    s = [100.0/(1.0+math.log(u/b)/LN15) for u, b in zip(us, TB)]
    return sum(s)/8.0, s

SHOTS = [
    ("v2366-c3cut", "6b11abf785ad43bbe0d5cdfa", "2026-12-04 01:50:48",
     [7.420, 7.010, 65.113, 415.713, 197.023, 195.507, 7.410, 7.490]),
    ("v2372-nkprobe", "6b11ba3285ad43bbe00bd5c0", "2026-12-04 02:51:30",
     [127.085, 126.168, 212.095, 574.216, 401.386, 308.659, 127.212, 126.672]),
]
lines = []
lines.append("")
lines.append("## §6 追补两发（12-04 01:50 与 02:51）")
lines.append("")
lines.append("> 本表由 `build/_verdicts_add.py` 从平台读数逐格复算（同刻 `tbest` = `[5.130,4.460,31.128,80.106,60.555,31.061,5.197,4.660]`）。")
lines.append("")
for name, sid, tm, us in SHOTS:
    m, s = mean(us)
    lines.append("### `%s` · sid `%s` · %s" % (name, sid, tm))
    lines.append("")
    lines.append("| 格 | µs | t/tbest | 分 |")
    lines.append("|---|---:|---:|---:|")
    for i, (u, sc) in enumerate(zip(us, s), 1):
        lines.append("| c%d | %.3f | %.3f× | %.2f |" % (i, u, u/TB[i-1], sc))
    lines.append("| **均分** | — | — | **%.2f** |" % m)
    lines.append("")
lines.append("**`v2366-c3cut` 判决 = 37.24，对同夜基线 `v2335`（38.83）取 **−1.59**（不是 −1.22：−1.22 是对着 01:20 的 A/A `v2202` 38.46 算的，A/A 本身就是窗口，不能当基线）。")
lines.append("")
lines.append("**`v2372-nkprobe` 是仪器炮**（mean 13.92 是它把自己每格拖慢 113~204 µs 的代价），**不计入停炮计数**。它买到的东西见 `ops/radius/v2372-nkprobe/NOTES.md` §4.2：")
lines.append("")
lines.append("- **发内真实单价 `P = 1.7698 ns/点`** ⇒ `v2337` 的 `4.761 ns/点` 作废（高 2.7 倍），「绝对解码」整族禁止引用。")
lines.append("- **`n(c3) = 17 515`**，与 `build/c3shape_REPORT.md` 的比值法 `17 600 ± 1 200` 差 0.5% ⇒ **两法互证**。")
lines.append("- **`n(c4) = 24 025`**（首次三位有效数字，落 `AGENTS §0.3` 箱 `[16 384, 24 576)` 贴顶）；`n(c5) ≥ 49 152`（饱和）；`n(c6)` 作废（自漂 ±7 µs）。")
lines.append("- **`n(c2/c8/c7) ≈ 1 793 / 1 807 / 2 157`** ⇒ µs 四格 `n` 全在 1 800~2 200，与「四格贴在 `t0(20)+prep = 6.471` 上」自洽。")
lines.append("- **纯寄存器标量算术 = 3.19 cycle/次**（`1.7698 ns × 1.8 GHz`）。对照 GM 标量读 73 / UB 标量访问 7.4 ⇒ **「标量贵」只能限定成「标量*访存*贵」**。")
lines.append("- **`k` 没解出来**（三通道共用单价 ⇒ 只给 `n+k`）⇒ `k(c3/c4/c5)` 仍是 `[未证]`。")
lines.append("")
lines.append("## §7 停炮计数更新：**已命中 3**")
lines.append("")
lines.append("| # | 包 | 均分 | Δ vs 同夜基线 |")
lines.append("|---:|---|---:|---:|")
lines.append("| 1 | `v2354-ubal` | 37.93 | −0.90 |")
lines.append("| 2 | `v2357-nq7` | 36.58 | −2.25 |")
lines.append("| 3 | `v2366-c3cut` | 37.24 | **−1.59** |")
lines.append("")
lines.append("⇒ **停炮条件①命中。性能炮停发，`build/POSTMORTEM_1204.md`（50 962 B / 657 行）已出。**")
lines.append("")
lines.append("**但 §7 里要加一条今晚才量出来的事实，它让「单发 ±0.5 可判」这条判据本身塌了**：")
lines.append("`v2357` 的 kernel 与基线**逐字节相同**（新门包在 `if (!wide_axis)` 里，八格里只有 c1/c7 真被改），"
             "而它读出一发 **−2.25** 均分。⇒ **零改动提交在本仓可以读 −2.25。**")
lines.append("**⇒ 以后报账只认逐格 µs（c1/c7/c8 ±0.05、c2 ±0.18 有实测重复性），均分差单独不作为判据。**")
lines.append("")
ADD = "\n".join(lines)
assert "\r" not in ADD
assert "§6 追补两发" not in t
b = (t + ADD).encode("utf-8")
io.open(P, "wb").write(b)
tt = b.decode("utf-8")
print("VERDICTS bytes=%d lines=%d CRLF=%d BOM=%s FFFD=%d CTRL=%d"
      % (len(b), tt.count("\n"), tt.count("\r\n"), tt.startswith("\ufeff"),
         tt.count("\ufffd"), len([c for c in tt if ord(c) < 32 and c not in "\n\t"])))
for name, sid, tm, us in SHOTS:
    m, s = mean(us)
    print("  %-16s mean=%.2f" % (name, m))
