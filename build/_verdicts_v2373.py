import io, math
P = r"build\VERDICTS_1204.md"
t = io.open(P, encoding="utf-8", newline="").read()
TB = [5.130, 4.460, 31.128, 80.106, 60.555, 31.061, 5.197, 4.660]
LN15 = math.log(1.5)
US = [7.333, 6.987, 66.449, 425.983, 198.954, 190.927, 7.310, 7.260]
BASE = [7.420, 7.010, 65.113, 415.713, 197.023, 195.507, 7.410, 7.490]  # v2366 @01:50
sc = [100.0/(1.0+math.log(u/b)/LN15) for u, b in zip(US, TB)]
m = sum(sc)/8.0
L = []
L.append("")
L.append("## §8 `v2373-c3fma`（12-04 03:21:50）—— **负结果，但买到一个族的死因**")
L.append("")
L.append("sid `6b11c14f85ad43bbe023f0db`，8/8 Pass，`precision_ratio` 全 1。")
L.append("")
L.append("| 格 | µs | t/tbest | 分 | Δ vs `v2366`@01:50 |")
L.append("|---|---:|---:|---:|---:|")
for i in range(8):
    L.append("| c%d | %.3f | %.3f× | %.2f | %+.3f |" % (i+1, US[i], US[i]/TB[i], sc[i], US[i]-BASE[i]))
L.append("| **均分** | — | — | **%.2f** | **−1.24** |" % m)
L.append("")
L.append("**预登记反证命中 2 条：**")
L.append("")
L.append("- **反证 1**：`c3` 必须降到 `≤60 µs`，实测 **66.449**（比基线 65.113 **慢 1.336**）⇒ 判负。")
L.append("- **反证 2**：`c4/c5` 升幅必须 `≤0.3 µs`，实测 `c4 +10.270` / `c5 +1.931` ⇒ 命中（`c4` 的 +10.27 超出量级，"
         "只能是窗口 —— 它们被 `segGate` 挡在原链之外，本包零暴露；但它同时说明**这一发的 `c4` 读数不可用于任何 A/B**）。")
L.append("")
L.append("### 8.1 这一发反解出的、今晚最硬的一条上界")
L.append("")
L.append("```")
L.append("预测的复核税 = 90 候选/核 × 27 cycle      = 1.35 µs")
L.append("实测的净回归 = 66.449 − 65.113           = +1.336 µs")
L.append("⇒ FMA 省下来的                           = 0")
L.append("```")
L.append("")
L.append("**删掉七条算术 lane-op 里的一条，节省 ∈ `[0, 1.3] µs`**（1.3 = `1.336 − 1.35` 减法的分辨率残余）。")
L.append("")
L.append("> **⇒ c3 全部 6~7 条算术 lane-op 的总价 ≤ 9.1 µs，占机身 52.756 µs 的 ≤17%。**")
L.append("> **⇒ 任何「压缩算术」路线（FMA / half / bf16 / 打包 / `MulAddDst`）的上限 = 9.1/2 ≈ 4.6 µs = +0.35 均分，"
         "到不了 +0.5 门槛。整族按此封杀，且这个上界是从一次真实判题读数反推的，不是模型。**")
L.append("")
L.append("**同类证据的第二个成员**：`v2366-c3cut` 删掉 44% 的 (查询,块) 对数（81→45），`c3` 也只动 `+0.074`（且在噪声内）。"
         "两条独立读数指向同一件事 —— **本仓机身的成本不由指令条数/运算次数决定**。")
L.append("")
L.append("**而且 `AGENTS §0.1` 早就写着**：「`v637-gmfloor` ＝ `＋全部查询的 8 条向量算术＋CompareScalar` ≈ **0**」。"
         "算术免费这条对 c1 早就测出来了，12-04 这夜没有把它用到 c3 上，是**记账失误而非新发现**。")
L.append("")
L.append("### 8.2 连带作废：`c3body2` 的 `A ≤ 6 cycle/(查询,块)` 上界")
L.append("")
L.append("它的两点解 `81A + 950 400B = 94 961` / `45A + 950 400B = 95 094 ⇒ 36A = −133`，"
         "两个点分别来自 `v2202` 与 `v2366`。但 `v2366` 的 `wideCut` 第二子门是 `nqAll*a.k <= 1024` ⇔ `k ≤ 113`，"
         "而 **`k(c3)` 至今未测**；若 `k ≥ 114`，则那两发的内核**实际上相同**，`−133 cycle` 是窗口噪声 ⇒ **`A` 完全没被约束**。")
L.append("")
L.append("⇒ **`c3body2` 的「每(查询,块)固定成本 ≤0.5%、全部 2.8× 都在每 lane-op 单价上」这条归因，降级为 `[未证]`。**"
         "`c3` 的 `0.60 cycle/点` 目前**没有任何经过验证的归因**。")
L.append("")
L.append("**剩余待拆的量**：机身 `94 961 cycle` 中 `≤9.1 µs` 是算术 ⇒ **`≥43 µs`（≥83%）不在算术里，位置未知。**"
         "下一个任务 = 把这 43 µs 反解到源行（`build/c3body3_REPORT.md`，只读，不发炮）。")
L.append("")
L.append("### 8.3 窗口读数附记（不许用于 A/B）")
L.append("")
L.append("本发 `c1 7.333 / c7 7.310 / c8 7.260` 比 `v2366` 的 `7.420 / 7.410 / 7.490` **全低**，而这三格本包零暴露（`µs` 薄路径未改）。"
         "同一时刻 `c4` 高 10.27 µs。⇒ **03:21 这个窗口比 01:50 暖，但不是均匀暖**；"
         "**任何跨这两发的逐格相减都必须带着「窗口」两个字**。")
L.append("")
ADD = "\n".join(L)
assert "\r" not in ADD
assert "§8 `v2373-c3fma`" not in t
b = (t + ADD).encode("utf-8")
io.open(P, "wb").write(b)
tt = b.decode("utf-8")
print("VERDICTS bytes=%d lines=%d CRLF=%d BOM=%s FFFD=%d CTRL=%d"
      % (len(b), tt.count("\n"), tt.count("\r\n"), tt.startswith("\ufeff"),
         tt.count("\ufffd"), len([c for c in tt if ord(c) < 32 and c not in "\n\t"])))
print("mean = %.2f" % m)
for i in range(8):
    print("  c%d %8.3f  %+8.3f" % (i+1, US[i], US[i]-BASE[i]))
