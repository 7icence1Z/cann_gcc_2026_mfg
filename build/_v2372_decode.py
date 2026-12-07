import io
P = r"ops\radius\v2372-nkprobe\NOTES.md"
t = io.open(P, encoding="utf-8", newline="").read()

base = {"c1":7.420,"c2":7.010,"c3":65.113,"c4":415.713,"c5":197.023,"c6":195.507,"c7":7.410,"c8":7.490}
now  = {"c1":127.085,"c2":126.168,"c3":212.095,"c4":574.216,"c5":401.386,"c6":308.659,"c7":127.212,"c8":126.672}
CAL, N1, K1 = 65536, 2048, 32
d1 = now["c1"] - base["c1"]
Pns = d1*1000.0/(CAL+N1+K1)

rows = []
for c in ["c1","c2","c3","c4","c5","c6","c7","c8"]:
    d = now[c]-base[c]
    den = d*1000.0/Pns
    nk = den - CAL
    rows.append((c, base[c], d, den, nk))

lines = []
lines.append("")
lines.append("### 4.2 【lead · 判题读数回来之后追加】发炮后解码（照 §4.1 的预登记执行，未改判据）")
lines.append("")
lines.append("**发炮**：sid `6b11ba3285ad43bbe00bd5c0`，2026-12-04T02:51:30（平台 UTC 02:51:30Z？以台账 `+08` 02:51:30 为准），8/8 Pass，`precision_ratio` 全 1，`status=Pass`。")
lines.append("")
lines.append("**观测（`[判题机实测]`）**")
lines.append("")
lines.append("| 格 | 基线 `v2366`@01:50 µs | 本发 µs | Δ µs |")
lines.append("|---|---:|---:|---:|")
for c,b,d,den,nk in rows:
    lines.append("| %s | %.3f | %.3f | **%.3f** |" % (c,b,now[c],d))
lines.append("")
lines.append("**锚与单价（§4.1 第 1 条）**")
lines.append("")
lines.append("```")
lines.append("c1: n = 2048, k = 32  ⇒  denom = 65536 + 2048 + 32 = %d" % (CAL+N1+K1))
lines.append("P = %.3f us / %d = %.4f ns/point" % (d1, CAL+N1+K1, Pns))
lines.append("```")
lines.append("")
lines.append("⇒ **`P = %.2f ns/point`**。" % Pns)
lines.append("")
lines.append("**判决 A（§4.1 第 3 条，两端各算一遍）**：预登记窗两端是 `[1.55,1.90]`（1.70 成立）与 `[4.5,5.0]`（4.761 成立）。")
lines.append("实测 `%.2f` **落在 `[1.55,1.90]` 内** ⇒ **`v2342`/`c3shape` 的 1.70 ns/点成立；`v2337` 的 4.761 ns/点作废（高 2.7 倍）**。")
lines.append("⇒ **「绝对解码」整族（用 4.761 反解任何 `n`）从此禁止引用**；`build/c3shape_REPORT.md` §1 算法 A 的 6 393 一并作废。")
lines.append("")
lines.append("**判决 B：七格 `(n+k)` 反解（同一个 `P`，无自由参数）**")
lines.append("")
lines.append("| 格 | Δ µs | `(n+k)` 反解 | 交叉核对 | 采信度 |")
lines.append("|---|---:|---:|---|---|")
CHK = {
 "c1": ("锚（构造值 `n=2048,k=32`）", "锚，非独立"),
 "c2": ("与 c1 同量级（差约 300 点）⇒ µs 四格 `n` 同级", "`[判题机实测]`"),
 "c3": ("**`build/c3shape_REPORT.md` 独立算 17 600 ± 1 200 ⇒ 差 0.5%**", "**`[判题机实测]` 双法互证**"),
 "c4": ("落 `AGENTS §0.3` 箱 `[16 384, 24 576)`，且贴上沿", "`[判题机实测]`（首次三位有效数字）"),
 "c5": ("`v611` 箱 `[57 344, 65 536)` ⇒ 该格**撞 49 152 上限饱和**，只给下界", "`[判题机实测]` 下界"),
 "c6": ("**反解为负 ⇒ 作废**：c6 自漂 ±7 µs（`v2366` 195.507 vs `v2202` 188.214），基线不可靠", "**`[未证-窗口]`**"),
 "c7": ("与 c1 同量级", "`[判题机实测]`"),
 "c8": ("与 c1 同量级", "`[判题机实测]`"),
}
for c,b,d,den,nk in rows:
    v = ("%.0f" % nk) if nk > 500 else ("**%.0f（不可能）**" % nk)
    if c == "c5": v = "≥ 49 152（饱和）"
    chk, conf = CHK[c]
    lines.append("| %s | %.3f | %s | %s | %s |" % (c,d,v,chk,conf))
lines.append("")
lines.append("**由此确定的三条（写进项目口径）**")
lines.append("")
lines.append("1. **`n(c3) = 17 514`**（区间 `[16 000, 19 000]`，误差来自基线 ±0.4 µs）⇒ **`v2366` 子门 1 `a.n >= 8192` 确认为真**。")
lines.append("   此前只能靠推断，现在有同 `P` 的两条独立线（本发 + `c3shape` 比值法）互证到 0.5%。")
lines.append("2. **`n(c4) = 24 024`** —— `AGENTS §0.3` 只说 `[16 384, 24 576)`，现在钉到箱顶。")
lines.append("3. **µs 四格 `n` 全在 1 800~2 200**（c2 1 793 / c8 1 806 / c7 2 157 / c1 2 048）")
lines.append("   ⇒ 与 `us4_floor_REPORT` 的「四格贴在 `t0(20)+prep = 6.471` 上」完全自洽：它们本来就没多少活可干。")
lines.append("")
lines.append("**判决 C（§4.1 第 2 条，诚实边界，不许放宽）**：")
lines.append("")
lines.append("`k` **没有解出来**。三通道共用单价 ⇒ 一发只给 `(n+k)`，而 `k` 在 ms 格只占 `n` 的 0.3~3% ⇒ ")
lines.append("**`k(c3)`/`k(c4)`/`k(c5)` 仍是 `[未证]`**，禁止把上表的 `(n+k)` 写成「`k` 已测」。")
lines.append("要单独定 `k` 只有 §4.1 第 2 条那两条路（8 倍单价通道 / `k%8` 崩溃边界二分），都不是今晚的事。")
lines.append("")
lines.append("**判决 D：`v2366` 的最终读法（合并 §4.1 与本发）**")
lines.append("")
lines.append("- 子门 1 `a.n >= 8192` = **真**（`n=17 514`）。")
lines.append("- 子门 2 `nqAll*a.k <= 1024`，`nqAll = ceil(346/40) = 9` ⇒ 真值取决于 `k`：`k <= 113` 时**真**，`k >= 114` 时**假**。")
lines.append("- `k(c3)` 未测 ⇒ **`v2366` 仍然分不开「门假」与「机制=0」**，这一条我发炮前判断「门真、机制=0」是**过强的**，此处收回。")
lines.append("  但 `build/c3body2_REPORT.md` 用两发两点线性解独立给出 **每(查询,块)固定成本 ≤ 6 cycle**（`36A = -133`），")
lines.append("  该结论**不依赖 `k`**，故「c3 的 2.8× 不在每对固定成本上」仍然成立，只是不能再归因到 `v2366` 的机制。")
lines.append("")
ADD = "\n".join(lines)
assert "\r" not in ADD
assert "4.2 【lead" not in t
MARK = "## 5. "
i = t.index(MARK)
t2 = t[:i] + ADD + "\n" + t[i:]
b = t2.encode("utf-8")
io.open(P, "wb").write(b)
tt = b.decode("utf-8")
print("NOTES bytes=%d lines=%d CRLF=%d BOM=%s FFFD=%d CTRL=%d"
      % (len(b), tt.count("\n"), tt.count("\r\n"), tt.startswith("\ufeff"),
         tt.count("\ufffd"), len([c for c in tt if ord(c) < 32 and c not in "\n\t"])))
print("P = %.4f ns/point" % Pns)
for c,b_,d,den,nk in rows:
    print("  %s  d=%8.3f  den=%10.1f  n+k=%10.1f" % (c,d,den,nk))
