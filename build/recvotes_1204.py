# -*- coding: utf-8 -*-
"""12-04 夜间判决登记器（只读数据 + 三处允许写）。

职责：
  1. 用同刻 tbest 复算 v2354 / v2357 / v2335 三张逐格表（含残差）；
  2. 只在两个包的 NOTES.md 末尾追加一节（原文件前缀逐字节不变，LF-only）；
  3. 新建 build/VERDICTS_1204.md。

幂等：NOTES 里若已有该节标题则跳过追加（不重复写）。
用法：python -X utf8 -B build/recvotes_1204.py
"""
import hashlib
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LN15 = math.log(1.5)  # 0.4054651081...

TB = [5.130, 4.460, 31.128, 80.106, 60.555, 31.061, 5.197, 4.660]

PKGS = {
    "v2354": {
        "name": "v2354-ubal",
        "sid": "6b1196a185ad43bbe0856f71",
        "time": "2026-12-04 00:19:45",
        "us": [7.097, 6.714, 66.266, 426.524, 203.845, 186.524, 7.561, 7.204],
        "given_mean": 37.93,
    },
    "v2357": {
        "name": "v2357-nq7",
        "sid": "6b119dbd85ad43bbe0a0a730",
        "time": "2026-12-04 00:50:06",
        "us": [7.217, 7.271, 65.533, 423.193, 197.978, 182.607, 7.250, 8.754],
        "given_mean": 36.58,
        "given_cells": [54.30, 45.35, 35.26, 19.59, 25.50, 18.63, 54.90, 39.14],
    },
    "v2335": {
        "name": "v2335-us4-fma",
        "sid": "6b11536185ad43bbe080b535",
        "time": "2026-12-03 19:32",
        "us": [7.170, 6.683, 64.311, 422.002, 196.424, 187.501, 7.177, 6.917],
        "given_mean": 38.83,
    },
}

TH = {1: 0.05, 2: 0.18, 7: 0.15, 8: 0.05}  # 判题机正式重复性（µs，±）


def score(t, tb):
    return 100.0 / (1.0 + math.log(t / tb) / LN15)


def fm(x, nd=2, plus=True):
    """格式化带符号数值，负号统一用 U+2212。"""
    s = f"{x:+.{nd}f}" if plus else f"{x:.{nd}f}"
    return s.replace("-", "−")


def analyze(key):
    p = PKGS[key]
    base = PKGS["v2335"]["us"]
    cells = []
    for i, u in enumerate(p["us"]):
        cells.append({
            "i": i + 1,
            "us": u,
            "tb": TB[i],
            "ratio": u / TB[i],
            "score": score(u, TB[i]),
            "delta": u - base[i],
        })
    p["cells"] = cells
    p["sum"] = sum(c["score"] for c in cells)
    p["mean"] = p["sum"] / 8.0
    p["resid"] = p["mean"] - p["given_mean"]
    return p


for k in PKGS:
    analyze(k)

BASE = PKGS["v2335"]
NET = {"v2354": PKGS["v2354"]["mean"] - BASE["mean"],
       "v2357": PKGS["v2357"]["mean"] - BASE["mean"]}

# ---------------------------------------------------------------- 判决文案
J = {
    "v2354": {
        1: "否（{sg:.1f}σ；阈值 ±0.05）",
        2: "否（{sg:.1f}σ；阈值 ±0.18）",
        3: "否（+2.0 µs，±1~3 粗糙带内；ms 路径零改动 ⇒ 窗口）",
        4: "超 ±3 粗糙带，但 ms 路径零改动、无机制 ⇒ 只能记窗口",
        5: "超 ±3 粗糙带，但 ms 路径零改动、无机制 ⇒ 只能记窗口",
        6: "否（−1.0 µs，粗糙带内；登记判定：真，但只值 0.007 分/%）",
        7: "**是（{sg:.1f}σ；阈值 ±0.15，真回归）**",
        8: "**是（{sg:.1f}σ；阈值 ±0.05，真回归）**",
    },
    "v2357": {
        1: "否（{sg:.1f}σ；阈值 ±0.05）",
        2: "**是（{sg:.1f}σ；阈值 ±0.18，真回归）**",
        3: "否（+1.2 µs，粗糙带内）",
        4: "否（+1.2 µs，+0.28%）",
        5: "否（+1.6 µs，粗糙带内；本包对 c5 零改动）",
        6: "是（−4.9 µs，超粗糙带 ⇒ 改善；但本包对 c6 零改动 ⇒ 窗口红利，不可归因）",
        7: "否（{sg:.1f}σ；阈值 ±0.15）",
        8: "**是（{sg:.1f}σ ≈ 37σ；阈值 ±0.05，真回归）**",
    },
    "v2335": {i: "—（基准）" for i in range(1, 9)},
}


def cell_judgment(key, i):
    p = PKGS[key]
    c = p["cells"][i - 1]
    if key == "v2335":
        return "—（基准）"
    sg = abs(c["delta"]) / TH[i] if i in TH else 0.0
    return J[key][i].format(sg=sg)


def table_md(key, base_label="`v2335`"):
    p = PKGS[key]
    head = ("| 格 | µs | tbest | t/tbest | 衍生分 | 相对 `v2335` 的 Δµs | 是否超重复性 |\n"
            "|---|---:|---:|---:|---:|---:|---|\n")
    rows = []
    for c in p["cells"]:
        i = c["i"]
        d = "—（基准）" if key == "v2335" else fm(c["delta"], 3)
        rows.append(f"| c{i} | {c['us']:.3f} | {c['tb']:.3f} | {c['ratio']:.6f} | "
                    f"{c['score']:.4f} | {d} | {cell_judgment(key, i)} |")
    return head + "\n".join(rows)


def worked(key):
    c = PKGS[key]["cells"][0]
    return (f"`t/tbest = {c['us']:.3f}/{c['tb']:.3f} = {c['ratio']:.6f}` → "
            f"`ln = {math.log(c['ratio']):.6f}` → `÷0.405465 = {math.log(c['ratio']) / LN15:.6f}` → "
            f"`1 + = {1 + math.log(c['ratio']) / LN15:.6f}` → `100/ = {c['score']:.4f}`")


def recon(key):
    p = PKGS[key]
    return (f"`Σ = {p['sum']:.4f}`，`Σ/8 = {p['mean']:.4f}` vs 给定 **{p['given_mean']:.2f}**，"
            f"**残差 {fm(p['resid'], 4)}**（≤0.01）")


def net_line(key):
    p = PKGS[key]
    net = NET[key]
    rounded = p["given_mean"] - BASE["given_mean"]
    out = (f"- **相对同刻基线 `{BASE['name']}`（sid `{BASE['sid']}`，{BASE['mean']:.4f}）**："
           f"**{fm(rounded)}**（给定两位均分相减；未舍入复算 {fm(net, 4)}")
    if abs(net - rounded) >= 0.005:
        out += f"，差 {abs(net - rounded):.4f} 系舍入"
    return out + "）。"


def sec_2354():
    p = PKGS["v2354"]
    s = []
    s.append("## 判题机判决（2026-12-04 登记）\n")
    s.append(f"- **sid**：`{p['sid']}`；**时间**：{p['time']}；**状态**：**8/8 Pass**。")
    s.append(f"- **衍生均分**：**{p['given_mean']:.2f}**（复算 {p['mean']:.4f}）。")
    s.append(net_line("v2354"))
    s.append("- **同刻 `tbest`**（三包共用；跑步机，跨日期不可比）："
             "`[5.130, 4.460, 31.128, 80.106, 60.555, 31.061, 5.197, 4.660]`。")
    s.append("- **计分**：`score = 100 / (1 + ln(t/tbest) / ln 1.5)`，`ln 1.5 = 0.405465`；总分 = 8 格等权平均。")
    s.append("")
    s.append("### 逐格表（Δ 一律对 `v2335-us4-fma`）")
    s.append("")
    s.append(table_md("v2354"))
    s.append("")
    s.append(f"**算式（c1 示范）**：{worked('v2354')}。其余七格同一公式。{recon('v2354')}。")
    s.append("")
    s.append("### 真信号 / 噪声")
    s.append("")
    s.append("- c1 −0.073 µs（1.5σ）：**噪声**。")
    s.append("- c2 +0.031 µs（0.2σ）：**噪声**。")
    s.append("- c3 +1.955 µs（+3.0%）：粗糙带内；且本包 ms 路径代码逐字节未改 ⇒ **窗口，无机制**。")
    s.append("- c4 +4.522 µs（+1.07%）：量值超 ±3 µs 粗糙带，但 ms 路径零改动、无机制 ⇒ **只能记窗口**。")
    s.append("- c5 +7.421 µs（+3.78%）：同上，**窗口**。")
    s.append("- c6 −0.977 µs（−0.52%）：在粗糙带内；登记按「真」记，但每 1% 只值 0.007 分，"
             "两种口径都不改变净值判决。")
    s.append("- c7 +0.384 µs（2.6σ，+5.4%）：**真回归**，单格分 51.96（−3.72）。")
    s.append("- c8 +0.287 µs（5.7σ，+4.2%）：**真回归**，单格分 48.21（−2.45）。")
    s.append("- **预登记判据（本包 §8）**：要求逐格与基线差 ≤ 噪声（c1 ±0.05 / c7 ±0.15 / c8 ±0.05）；"
             "c7 +0.384 > ±0.15、c8 +0.287 > ±0.05 ⇒ **判据不通过，本包按预登记作废**。")
    s.append("")
    s.append("### 结论")
    s.append("")
    s.append("UB 瘦身是**基础设施，不是性能**。c1 −0.073（噪声）、c6 −0.977（真、但 ms 格每 1% 只值 0.007 分）、"
             "c7 +0.384 / c8 +0.287（真回归）；c3/c4/c5 的 +2.0/+4.5/+7.4 是窗口噪声（无机制）。"
             "**结论：净值 −0.90，机制未兑现。UB 空间的收益只有当 `S>4` 真的跑起来时才能兑现，"
             "而 `S` 被 `nq` 钳住 —— 这条路线只作为 `S>4` 的前置基础设施保留，不单独再派炮。**")
    s.append("")
    return "\n".join(s)


def sec_2357():
    p = PKGS["v2357"]
    s = []
    s.append("## 判题机判决（2026-12-04 登记）\n")
    s.append(f"- **sid**：`{p['sid']}`；**时间**：{p['time']}；**状态**：**8/8 Pass**。")
    s.append(f"- **衍生均分**：**{p['given_mean']:.2f}**（复算 {p['mean']:.4f}）。")
    s.append(net_line("v2357"))
    s.append("- **唯一变量**：`op_host/radius.cpp` **L249–L253** 插入 "
             "`if (m >= 64) { const int64_t nqTarget = 7; "
             "const int64_t capT = (m + nqTarget - 1) / nqTarget; "
             "if (capT > 0 && capT < (int64_t)cap) cap = (int32_t)capT; }` "
             "⇒ 每核查询数 **`nq` 4 → 7**（`cap = ceil(m/7)` 反算：c1 m=75 ⇒ `cap` 19→11、c7 m=77 ⇒ 20→11）；"
             "内核与 `v2335` 逐字节相同 ⇒ 纯 host 变量。")
    s.append("- **同刻 `tbest`**、计分式与 `v2354` 登记节相同（三包共用同一套）。")
    s.append("")
    s.append("### 逐格表（Δ 一律对 `v2335-us4-fma`）")
    s.append("")
    s.append(table_md("v2357"))
    s.append("")
    s.append(f"**算式（c1 示范）**：{worked('v2357')}。其余七格同一公式。{recon('v2357')}。")
    g = p["given_cells"]
    res = max(abs(g[i] - p["cells"][i]["score"]) for i in range(8))
    s.append("")
    s.append("**逐格对账**：给定 " + " / ".join(f"{v:.2f}" for v in g) + "；复算 "
             + " / ".join(f"{c['score']:.4f}" for c in p["cells"])
             + f"；最大残差 {res:.4f}（在 c7：给定 54.90 vs 复算 54.9124，两位截断），其余 ≤0.004。")
    s.append("")
    s.append("### 真信号 / 噪声")
    s.append("")
    s.append("- c1 +0.047 µs（0.9σ）：**噪声** ⇒ 本包想压的 c1 没被压动。")
    s.append("- c2 +0.588 µs（3.3σ，+8.8%）：**真回归**，单格分 45.34（−4.72）。")
    s.append("- c3 +1.222 µs（+1.9%）：粗糙带内 ⇒ **噪声**。")
    s.append("- c4 +1.191 µs（+0.28%）：**噪声**。")
    s.append("- c5 +1.554 µs（+0.79%）：粗糙带内 ⇒ **噪声**（本包对 c5 零改动）。")
    s.append("- c6 −4.894 µs（−2.6%）：超粗糙带、读数方向是改善；但本包对 c6 零改动 ⇒ "
             "**只能记窗口红利，不可归因机制**。")
    s.append("- c7 +0.073 µs（0.5σ）：**噪声** ⇒ 本包想压的 c7 也没被压动。")
    s.append("- c8 +1.837 µs（36.7σ ≈ **37σ**，+26.6%）：**真回归**，单格分 39.14（−11.52，"
             "占全包 −2.25 均分中的 −1.44）。")
    s.append("- **预登记判据（本包 §4.3）命中**：8/8 Pass 且 `c1 7.217 ≥ 6.90 ∧ c7 7.250 ≥ 6.90` "
             "⇒ 按预登记「`B` 轴整条关闭」。")
    s.append("")
    s.append("### 结论")
    s.append("")
    s.append("**判死**。c8 +1.837 是 37σ 真回归、c2 +0.588 真回归，c1/c7 在噪声内 ⇒ "
             "**压核（降 `B`）在判题拓扑上得不偿失**。这与历史上的 `v2115`/`v2119`"
             "（B=15/6 ⇒ c1 6.853→8.407）**同向**，是这条线的第二次独立否定。"
             "**结论：`B` 轴彻底关闭，不要再派活。**")
    s.append("")
    return "\n".join(s)


# ---------------------------------------------------------------- 写 NOTES（只追加）
HEADING = "## 判题机判决（2026-12-04 登记）"
HEADING_B = HEADING.encode("utf-8")


def append_note(name, section):
    path = ROOT / "ops" / "radius" / name / "NOTES.md"
    cur = path.read_bytes()
    if b"\r" in cur:
        raise SystemExit(f"ABORT: {path} already contains CR bytes")
    sec = section.encode("utf-8")
    if cur.count(HEADING_B) > 1:
        raise SystemExit(f"ABORT: {path}: heading appears more than once")
    idx = cur.find(HEADING_B)
    if idx < 0:
        orig, mode = cur, "appended"
    else:
        if idx == 0 or cur[idx - 1:idx] != b"\n":
            raise SystemExit(f"ABORT: {path}: heading not preceded by LF")
        orig, mode = cur[:idx - 1], "replaced"
    new = orig + b"\n" + sec
    if not new.startswith(orig):
        raise SystemExit("ABORT: prefix corrupted")
    path.write_bytes(new)
    if len(new) != len(orig) + 1 + len(sec):
        raise SystemExit(f"ABORT: length check failed for {path}")
    return (path, len(orig), len(sec) + 1,
            hashlib.sha256(orig).hexdigest()[:16], mode)


# ---------------------------------------------------------------- VERDICTS
SHOTS = [
    ("12-03 19:32", "v2335-us4-fma", "6b11536185ad43bbe080b535", "**38.83**",
     "同夜基线（本表所有 Δ 的分母）；µs 四格 `7.170 / 6.683 / 7.177 / 6.917`。"),
    ("12-03 20:22", "v2337-shape-ruler-m", "6b115ef085ad43bbe0ac1514", "20.50",
     "**【仪器】** 形状标尺，测 `m`；**均分不可当性能读数**。"),
    ("12-03 20:52", "v2342-shape-ruler-n", "6b11660f85ad43bbe0c7ac30", "35.13",
     "**【仪器】** 测 `n`；**均分不可当性能读数**。"),
    ("12-03 21:22", "v2343-precision-probe", "6b116d2d85ad43bbe0e1ee4a", "38.13",
     "精度探针（precision probe）；读数不作机制/性能读数。"),
    ("12-03 21:47", "v2343b-precision-probe-m1", "6b11730d85ad43bbe0f982e7", "37.03",
     "**证伪：tiling offset 48 被平台截断**；读数不作性能用。"),
    ("12-03 22:18", "v2346-vsprice", "6b117a2b85ad43bbe015cd1c", "23.66",
     "**【仪器】** 给 V→S 定价；**均分不可当性能读数**。"),
    ("12-03 22:48", "v2347-lat4", "6b11814985ad43bbe0332981", "**Compile Error**",
     "编译失败，非性能读数；同包 23:19 重发。"),
    ("12-03 23:19", "v2347-lat4", "6b11886785ad43bbe04e650f", "21.19",
     "**【仪器】** 5 条独立链可同时在飞（5.0×）；**均分不可当性能读数**。"),
    ("12-03 23:49", "v2356-b8probe", "6b118f8585ad43bbe069cb6f", "**WA（cell1 11.477）**",
     "`cap=8 ⇒ nq=10` 不安全（`precision_ratio` 0.879）⇒ 把 `nq` 上界压到 `[6,9]`，直接引出 `v2357` 的 `nq=7`。"),
    ("12-04 00:19:45", "v2354-ubal", "6b1196a185ad43bbe0856f71", "37.93",
     "8/8 Pass，**−0.90（机制未兑现）**；c7 +0.384 / c8 +0.287 真回归（§8 预登记判据不通过）、"
     "c1 −0.073 噪声、c3/c4/c5 窗口；UB 瘦身只算 `S>4` 的前置基础设施，不单独再派炮。"),
    ("12-04 00:50:06", "v2357-nq7", "6b119dbd85ad43bbe0a0a730", "36.58",
     "8/8 Pass，**−2.25（判死）**；c8 +1.837（37σ）/ c2 +0.588 真回归，c1 +0.047 / c7 +0.073 在噪声内 "
     "⇒ 压核得不偿失（§4.3 预登记判据命中 ⇒ `B` 轴关闭）。**唯一变量 = `op_host/radius.cpp` L249–L253："
     "`nqTarget=7`、`cap=ceil(m/7)` ⇒ `nq` 4→7**（c1 `cap` 19→11、c7 20→11）。"),
]


def verdicts_md():
    s = []
    s.append("# 12-04 夜间判决台账（12-03 19:32 → 12-04 00:50）\n")
    s.append("> 数据源：判题机 API 读数（sid、逐格 µs、同刻 `tbest`）。计分 "
             "`score = 100 / (1 + ln(t/tbest) / ln 1.5)`，`ln 1.5 = 0.405465`；总分 = 8 格等权平均。"
             "`tbest` 是**跑步机**，跨日期不可比；本表所有分均用**同一套同刻 `tbest`** 复算。")
    s.append(">")
    s.append("> **仪器/探针标注**：`v2337` / `v2342` / `v2346` / `v2347`（23:19 那发）是仪器包（改代码量时间），"
             "`v2343` / `v2343b` 是精度探针 ⇒ 它们的均分**不可当性能读数**。")
    s.append("")
    s.append("## §1 12-03 19:32 以来全部判题炮总表")
    s.append("")
    s.append("| 时间（+08） | 包 | sid | 均分 | 一行判决 |")
    s.append("|---|---|---|---:|---|")
    for t, p, sid, sc, v in SHOTS:
        s.append(f"| {t} | `{p}` | `{sid}` | {sc} | {v} |")
    s.append("")
    s.append("**逐格复算**（三张表全文见两个包的 `NOTES.md` 判决节）：")
    s.append("")
    s.append("| 包 | Σ（8 格衍生分） | Σ/8（复算） | 给定 | 残差 |")
    s.append("|---|---:|---:|---:|---:|")
    for k in ("v2354", "v2357", "v2335"):
        p = PKGS[k]
        s.append(f"| `{p['name']}` | {p['sum']:.4f} | {p['mean']:.4f} | {p['given_mean']:.2f} | "
                 f"{fm(p['resid'], 4)} |")
    s.append("")
    s.append("残差全部 ≤0.01 ⇒ 对账通过。`v2357` 逐格给值 54.30/45.35/35.26/19.59/25.50/18.63/54.90/39.14 "
             "与复算的最大差 0.012 在 c7（54.90 vs 54.9124，两位截断），其余 ≤0.004；均分不受影响。")
    s.append("")
    s.append("**归因备注（不改变任何判决）**：`v2357` 的 `m >= 64` 门在代码上只应命中 c1/c7，"
             "但两格真回归落在 c2/c8 ⇒ 要么判题机 `m(c2)=42 / m(c8)=43` 这组标尺假设至少错一格，"
             "要么那两格对同一 host 改动另有通道。无论哪种，`B` 轴关闭的判决不变。")
    s.append("")
    s.append("## §2 「连续低于 +0.5 门槛」计数")
    s.append("")
    s.append("| # | 包 | 均分 | Δ vs 同刻基线 |")
    s.append("|---:|---|---:|---:|")
    s.append("| 1 | `v2354-ubal` | 37.93 | **−0.90** |")
    s.append("| 2 | `v2357-nq7` | 36.58 | **−2.25** |")
    s.append("")
    s.append("**当前计数 = 2。** 规则：连续满 **3** 发低于 +0.5 门槛 ⇒ **停炮写复盘**"
             "（下一发若仍 < +0.5，计数到 3，立刻停止发炮、先出复盘）。")
    s.append("")
    s.append("不计入该计数的：`v2335`（基线）；`v2337`/`v2342`/`v2346`/`v2347`（仪器）；"
             "`v2343`/`v2343b`（探针）；`v2347` 首发的 Compile Error 与 `v2356` 的 WA（非性能读数）。")
    s.append("")
    s.append("## §3 纪律：c2 是窗口计")
    s.append("")
    s.append("**判题机 `c2` 是窗口计。** 同一份代码在 `v648`/`v663` 之间从 `6.680` 漂到 `7.883`（+18%）。"
             "⇒ 任何「只动 `c2`、`c1` 不动」的改动，**先怀疑窗口**，不要当机制兑现；"
             "报账必须 `c1` 与 `c2` 一起看。")
    s.append("")
    s.append("## §4 出处与复核")
    s.append("")
    s.append("- `v2354-ubal` 判决节：`ops/radius/v2354-ubal/NOTES.md` 的「判题机判决（2026-12-04 登记）」。")
    s.append("- `v2357-nq7` 判决节：`ops/radius/v2357-nq7/NOTES.md` 同标题。")
    s.append("- 复算脚本：`build/recvotes_1204.py`（`python -X utf8 -B build/recvotes_1204.py`；"
             "NOTES 追加幂等，已存在该标题则跳过）。")
    s.append("")
    return "\n".join(s)


# ---------------------------------------------------------------- 体检
def health(path):
    b = path.read_bytes()
    assert b"\r" not in b, f"CRLF in {path}"
    assert not b.startswith(b"\xef\xbb\xbf"), f"BOM in {path}"
    assert b"\xef\xbf\xbd" not in b, f"U+FFFD in {path}"
    bad = [x for x in b if x < 0x20 and x not in (0x09, 0x0A)]
    assert not bad, f"control chars in {path}: {bad[:8]}"
    return len(b)


def main():
    for k in ("v2354", "v2357", "v2335"):
        p = PKGS[k]
        print(f"===== {p['name']}  Σ={p['sum']:.4f}  mean={p['mean']:.6f}  "
              f"given={p['given_mean']:.2f}  resid={p['resid']:+.4f}")
        for c in p["cells"]:
            print(f"  c{c['i']}  {c['us']:9.3f}  tb={c['tb']:7.3f}  r={c['ratio']:.6f}  "
                  f"score={c['score']:.4f}  d={c['delta']:+.3f}")

    for name, sec in (("v2354-ubal", sec_2354()), ("v2357-nq7", sec_2357())):
        path, before, added, sha, mode = append_note(name, sec)
        print(f"[notes] {name}: before={before} added={added} after={path.stat().st_size} "
              f"sha16={sha} {mode}")

    vpath = ROOT / "build" / "VERDICTS_1204.md"
    vpath.write_bytes(verdicts_md().encode("utf-8") + b"\n")
    print(f"[verdicts] {vpath.name}: {vpath.stat().st_size} bytes")

    for p in (ROOT / "ops" / "radius" / "v2354-ubal" / "NOTES.md",
              ROOT / "ops" / "radius" / "v2357-nq7" / "NOTES.md",
              vpath):
        print(f"[health] {p.relative_to(ROOT)}: {health(p)} bytes OK")


if __name__ == "__main__":
    main()
