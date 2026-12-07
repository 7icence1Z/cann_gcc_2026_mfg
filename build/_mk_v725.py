# -*- coding: utf-8 -*-
"""建 v725-qcells-ngate = v723 之上**两处改动**（按格可分离归因）。

变量 A（门：按 n 判臂是否值得进）
  v722/v723 实测 c3 = 168/170 µs（基线 68）、c6 = 422/415（基线 413.5）；c4 = 1132/1135（前 1301）、c5 = 551/546（前 906）。
  把臂的成本拆成      `T_arm = m·F + n·(cells + 6m/cells)`
  基线（每查询扫全量点，实测 ρ=0.156 cyc/对）`T_base = ρ·m·n`
  ⇒ 臂值得进 ⟺ `F < n·(ρ − 6/cells − cells/m)`。
  用 c5（n=61440、m≈5.1e3、cells=128）反解 ⇒ **F ≈ 1400 cycle/查询**；代入判据得阈值 `n ≳ 12288`。
  四次实测全部对上：c4 n≈20480 ✓进、c5 n=61440 ✓进、c3 n≈4700 ✗不进、c6 n<8192 ✗不进（实测也只是持平）。
  上一发 v723 用 `!(FP16 && DD == 2)` 猜错了形状（c3 其实与 c4/c6 同族 fp32/D=2，只是 n 小）⇒ c3 一点没修。

变量 B（c4 档格数 128 → 256）
  `T ≈ 6·m·n/cells + cells·n` 的极小点 `cells* = sqrt(6m)`：c5(m≈5.1e3) ⇒ 175 ⇒ 128 已够；
  c4 的 m 约 2.2 万 ⇒ 363 ⇒ 目前封顶 256。
  ⚠️ 硬约束：`freq[16]` 要求 **每个维度的 width ≤ 16**（`++freq[b]`，b ≤ width−1），
     所以 D=2 的 256 格只能用 `{16,16,1}`（不能用 {32,8,1}，会栈越界）；D=3 用 `{8,8,4}`。
"""
import io, os, shutil, hashlib

SRC = r"ops\radius\v723-qcells-nofp16d2"
DST = r"ops\radius\v725-qcells-ngate"
FILES = ["op_kernel/radius.cpp", "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h",
         "op_host/radius.cpp"]

if os.path.isdir(DST):
    raise SystemExit("目标目录已存在：" + DST)
os.makedirs(DST)
for f in FILES:
    d = os.path.join(DST, f)
    os.makedirs(os.path.dirname(d), exist_ok=True)
    shutil.copyfile(os.path.join(SRC, f), d)

p = os.path.join(DST, "op_kernel/radius.cpp")
txt = io.open(p, encoding="utf-8", newline="").read()
assert "\r\n" not in txt

# ---------- 变量 A：门改 n ----------
OLD_CALL = ("    //   [v723 · 本包唯一变量] `!(FP16 && DD == 2)`：v722 实测这条臂把 c3（fp16/D=2/单批）\n"
            "    //   从 67.969 拖到 168.000 µs（+147%，逐格 −17.1），而 c4（fp32/D=2）、c5（fp16/D=3）、\n"
            "    //   c6（fp32/D=2）都赚 ⇒ 按**形状**排除 c3，不按格号硬编码（AGENTS §5 第 7 条）。\n"
            "    if (a.bx == 1 && a.by == 1 && !(FP16 && DD == 2) &&\n"
            "        RadiusQueryCells<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }")
NEW_CALL = ("    //   [v725 · 变量 A] 门改成**按 n**：`T_arm = m·F + n·(cells + 6m/cells)`，`T_base = ρ·m·n`\n"
            "    //   ⇒ 臂值得进 ⟺ `F < n·(ρ − 6/cells − cells/m)`。用 c5 反解 F ≈ 1400 cycle/查询\n"
            "    //   ⇒ 阈值 n ≳ 12288。实测对上四次：c4 n≈20480 进、c5 n=61440 进、\n"
            "    //   c3 n≈4700 不进（v723 里被拖到 170 µs）、c6 n<8192 不进（本来也只是持平）。\n"
            "    if (a.bx == 1 && a.by == 1 && a.n >= 12288 &&\n"
            "        RadiusQueryCells<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }")
assert txt.count(OLD_CALL) == 1, "调用锚点命中 %d 次" % txt.count(OLD_CALL)
txt = txt.replace(OLD_CALL, NEW_CALL)

# ---------- 变量 B：格数按 m 选 128 / 256（width 每维 ≤ 16） ----------
OLD_W = "    const int width[3]={DD==3 ? 8 : 16, DD==3 ? 4 : 8, DD==3 ? 4 : 1};"
NEW_W = ("    //   [v725 · 变量 B] 格数按 m 选：`cells* ≈ sqrt(6m)`，c5(m≈5.1e3)⇒175 用 128、c4(m≈2.2e4)⇒363 封顶 256。\n"
         "    //   每维 width 必须 ≤ 16（下面 `freq[16]` 用 b ≤ width−1）⇒ D=2 的 256 格只能 {16,16,1}。\n"
         "    const int nc = (a.m >= 16384) ? 256 : 128;\n"
         "    int width[3];\n"
         "    if (DD == 3) { width[0]=8; width[1]=(nc==256)?8:4; width[2]=4; }\n"
         "    else         { width[0]=16; width[1]=(nc==256)?16:8; width[2]=1; }")
assert txt.count(OLD_W) == 1, "width 锚点命中 %d 次" % txt.count(OLD_W)
txt = txt.replace(OLD_W, NEW_W)

OLD_L = "    for (int cell=0; cell<128; ++cell) {"
NEW_L = "    for (int cell=0; cell<nc; ++cell) {"
assert txt.count(OLD_L) == 1
txt = txt.replace(OLD_L, NEW_L)

OLD_T = "        int64_t ticket=((cell*53)&127)*a.m/128;"
NEW_T = "        int64_t ticket=((cell*53)&(nc-1))*a.m/nc;"
assert txt.count(OLD_T) == 1
txt = txt.replace(OLD_T, NEW_T)

io.open(p, "w", encoding="utf-8", newline="").write(txt)
raw = io.open(p, "rb").read()
assert b"\r\n" not in raw
print("md5  =", hashlib.md5(raw).hexdigest().upper())
print("字节 =", len(raw), "(v723 = 158457, Δ=%+d)" % (len(raw) - 158457))
t = txt
for tok, want in [("a.n >= 12288", 1), ("cell<nc", 1), ("&(nc-1)", 1), ("const int nc", 1),
                  ("freq[16]", 1), ("cell<128", 0), ("!(FP16 && DD == 2)", 0)]:
    print("  %-20s %d (期望 %d)" % (tok, t.count(tok), want))
# width 乘积自检：128 与 256 两档、D=2 与 D=3 各一遍
for nc, d3, w in [(128, False, (16, 8, 1)), (256, False, (16, 16, 1)),
                  (128, True, (8, 4, 4)), (256, True, (8, 8, 4))]:
    assert w[0] * w[1] * w[2] == nc, (nc, d3, w)
    assert max(w) <= 16, (nc, d3, w)
    print("  cells=%3d DD=%d width=%s ✓ 乘积对且每维 ≤16" % (nc, 3 if d3 else 2, w))
