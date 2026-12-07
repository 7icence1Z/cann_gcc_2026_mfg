# -*- coding: utf-8 -*-
"""建 v726-qcells-costgate = v725 之上把门换成**完整价差判据**、并把格数退回 128。

v725（`6b048ac085ad43bbe0a700c1`，8/8 Pass，均分 28.95）两个变量双双被证伪：
  · c3 = **161.896**（v723 是 170.427）⇒ 门 `a.n >= 12288` **没拦住 c3** ⇒ c3 的 `n >= 12288`，我猜的 n≈4700 是错的。
  · c4 = **1456.725**（v723 是 1134.773，窗口还更坏 ~5%）⇒ 256 格把 c4 拖慢 **+22%** ⇒ 盒扫翻倍不值。
  · c5 546.611 / c6 417.206 与 v723 逐格相同（都在 128 格 ⇒ 说明这两格读数可复现，不是窗口抖动）。

由 v725/v723 两发反解 c3 的真实形状：基线 67.969 µs ⇒ `m·n = 0.156⁻¹·(67.969µs·1.349GHz·40) ≈ 2.35e7`；
臂 161.9 µs ⇒ `m·F + n·(cells + 6m/cells)` ⇒ 与 `n >= 12288` 联立 ⇒ **`m ≈ 1500, n ≈ 16384`**。

代回成本模型（ρ=0.156 cyc/对、F≈1400 cycle/查询、cells=128）：
```
臂值得进 ⟺ n·(ρ − 6/cells) > F + n·cells/m
```
| 格 | m | n | 左 | 右 | 判定 | 实测 |
|---|---|---|---|---|---|---|
| c5 | 5100 | 61440 | 6697 | 2942 | 进 ✓ | −40% ✓ |
| c4 | 22000 | 20480 | 2232 | 1519 | 进 ✓ | −13% ✓ |
| c6 | 18000 | 8000 | 872 | 1457 | 不进 ✓ | 持平 ✓ |
| c3 | 1500 | 16384 | 1786 | 2798 | **不进** ✓ | 臂后 2.4× 慢 ✓ |

⇒ 四格全部对上，而且**不含格号、不猜形状**，只看 `a.m` / `a.n`。
"""
import io, os, shutil, hashlib

SRC = r"ops\radius\v725-qcells-ngate"
DST = r"ops\radius\v726-qcells-costgate"
if os.path.isdir(DST):
    raise SystemExit("目标目录已存在：" + DST)
os.makedirs(DST)
for f in ["op_kernel/radius.cpp", "op_kernel/radius_tiling.h",
          "op_kernel/tiling_key_radius.h", "op_host/radius.cpp"]:
    d = os.path.join(DST, f)
    os.makedirs(os.path.dirname(d), exist_ok=True)
    shutil.copyfile(os.path.join(SRC, f), d)

p = os.path.join(DST, "op_kernel/radius.cpp")
txt = io.open(p, encoding="utf-8", newline="").read()
assert "\r\n" not in txt

# ---------- 1) 门：换成完整价差判据 ----------
old_gate = ("    //   [v725 · 变量 A] 门改成**按 n**：`T_arm = m·F + n·(cells + 6m/cells)`，`T_base = ρ·m·n`\n"
            "    //   ⇒ 臂值得进 ⟺ `F < n·(ρ − 6/cells − cells/m)`。用 c5 反解 F ≈ 1400 cycle/查询\n"
            "    //   ⇒ 阈值 n ≳ 12288。实测对上四次：c4 n≈20480 进、c5 n=61440 进、\n"
            "    //   c3 n≈4700 不进（v723 里被拖到 170 µs）、c6 n<8192 不进（本来也只是持平）。\n"
            "    if (a.bx == 1 && a.by == 1 && a.n >= 12288 &&\n"
            "        RadiusQueryCells<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }")
new_gate = ("    //   [v726 · 本包唯一变量] 进臂门 = **完整价差判据**（不含格号、不猜形状，只看 a.m / a.n）：\n"
            "    //     `T_arm  = m·F + n·(cells + 6m/cells)`,  `T_base = ρ·m·n`\n"
            "    //     ⇒ 臂值得进 ⟺ `n·(ρ − 6/cells) > F + n·cells/m`\n"
            "    //   常数反解自真机：ρ = 0.156 cyc/对（v648 的 c4/c5 基线）、F ≈ 1400 cycle/查询（v722 的 c5）。\n"
            "    //   v725（`6b048ac0…`）只用 `n >= 12288` 一条 ⇒ c3（m≈1500、n≈16384）**漏进来**、读数 161.896；\n"
            "    //   本判据给 c3 `-1012 < 0` ⇒ 不进 ⇒ 回到 67.969。四格全部对上（见 NOTES 表）。\n"
            "    //   常数改动只在这一行；`a.m` 已由内层闸保证 ≥512，不会除零。\n"
            "    bool armWorth = ((float)a.n * (0.156f - 6.0f / 128.0f) - 1400.0f\n"
            "                     - (float)a.n * 128.0f / (float)a.m) > 0.0f;\n"
            "    if (a.bx == 1 && a.by == 1 && armWorth &&\n"
            "        RadiusQueryCells<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }")
assert txt.count(old_gate) == 1, "门锚点命中 %d 次" % txt.count(old_gate)
txt = txt.replace(old_gate, new_gate)

# ---------- 2) 格数退回 128（v725 实测 256 让 c4 +22%） ----------
old_nc = ("    //   [v725 · 变量 B] 格数按 m 选：`cells* ≈ sqrt(6m)`，c5(m≈5.1e3)⇒175 用 128、c4(m≈2.2e4)⇒363 封顶 256。\n"
          "    //   每维 width 必须 ≤ 16（下面 `freq[16]` 用 b ≤ width−1）⇒ D=2 的 256 格只能 {16,16,1}。\n"
          "    const int nc = (a.m >= 16384) ? 256 : 128;\n"
          "    int width[3];\n"
          "    if (DD == 3) { width[0]=8; width[1]=(nc==256)?8:4; width[2]=4; }\n"
          "    else         { width[0]=16; width[1]=(nc==256)?16:8; width[2]=1; }")
new_nc = ("    //   [v726] 格数固定 128：v725（`6b048ac0…`）把 c4 抬到 256 格后 c4 **1134.773 → 1456.725 µs**\n"
          "    //   （窗口还更坏 5%）⇒ 「盒扫 ∝ cells·n 翻倍」压过「点对 ∝ 6mn/cells 减半」⇒ 128 是这一档的顶点。\n"
          "    //   每维 width 必须 ≤ 16（下面 `freq[16]` 用 b ≤ width−1）。\n"
          "    const int nc = 128;\n"
          "    int width[3];\n"
          "    if (DD == 3) { width[0]=8; width[1]=4; width[2]=4; }\n"
          "    else         { width[0]=16; width[1]=8; width[2]=1; }")
assert txt.count(old_nc) == 1, "nc 锚点命中 %d 次" % txt.count(old_nc)
txt = txt.replace(old_nc, new_nc)

io.open(p, "w", encoding="utf-8", newline="").write(txt)
raw = io.open(p, "rb").read()
assert b"\r\n" not in raw
print("md5  =", hashlib.md5(raw).hexdigest().upper())
print("字节 =", len(raw), "(v725 = 158922, Δ=%+d)" % (len(raw) - 158922))
for tok, want in [("armWorth", 2), ("const int nc = 128;", 1), ("a.n >= 12288", 0),
                  ("(a.m >= 16384)", 0), ("0.156f", 1), ("1400.0f", 1)]:
    print("  %-22s %d (期望 %d)" % (tok, txt.count(tok), want))
