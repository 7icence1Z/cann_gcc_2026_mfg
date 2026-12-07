# -*- coding: utf-8 -*-
"""建 v723-qcells-nofp16d2 = v722 之上**只改一处**：调用点加 `!(FP16 && DD == 2)`。

为什么只改这一处（v722 真机读数 sid 6b047cb085ad43bbe08a8e47）：
  c4 -13.0%（校正窗口 -18%）、c5 -39.2%（校正 -43%）、c6 校正 ~-4% ⇒ **机制成立**；
  c3 67.969 → 168.000（+147%）⇒ 这一格必须排除，否则吃掉 17.1 逐格。
  c3 = fp16/D=2，c4 = fp32/D=2，c5 = fp16/D=3，c6 = fp32/D=2
  ⇒ `!(FP16 && DD == 2)` 恰好只排除 c3，按**形状**排除而非格号。

为什么**不动格数**：把成本写成 `A·cells·n + B·m·n/cells`
  盒测试 = `cells·n` 条 lane；精确判定 = `m·n/cells` 个点对（三维均匀分布下每格 query 数 × 每格点数 × cells = m·n/cells）。
  用 v722 的 551 µs 反解：总核周期 ≈ 551µs×1.349GHz×40 = 29.7M；
  盒测试 7.9M lane ≈ 占 26%，点对 2.45M ≈ 12 cycle/对 ⇒ 点对是绝对大头。
  ⇒ 最优点 `cells* = sqrt(B·m/A) = sqrt(12×5100/1) ≈ 247`，128 格已经贴着它；
    降到 32 格会把点对变成 4 倍（980 万）而只省盒测试 ⇒ 会慢约 4 倍。**不改。**
"""
import io, os, shutil, hashlib

SRC = r"ops\radius\v722-qcells-arm"
DST = r"ops\radius\v723-qcells-nofp16d2"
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

OLD = ("    if (a.bx == 1 && a.by == 1 &&\n"
       "        RadiusQueryCells<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }")
NEW = ("    //   [v723 · 本包唯一变量] `!(FP16 && DD == 2)`：v722 实测这条臂把 c3（fp16/D=2/单批）\n"
       "    //   从 67.969 拖到 168.000 µs（+147%，逐格 −17.1），而 c4（fp32/D=2）、c5（fp16/D=3）、\n"
       "    //   c6（fp32/D=2）都赚 ⇒ 按**形状**排除 c3，不按格号硬编码（AGENTS §5 第 7 条）。\n"
       "    if (a.bx == 1 && a.by == 1 && !(FP16 && DD == 2) &&\n"
       "        RadiusQueryCells<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }")
assert txt.count(OLD) == 1, "调用锚点命中 %d 次" % txt.count(OLD)
txt = txt.replace(OLD, NEW)

# 格数必须仍是 128（本包不动它）
for tok in ["cell<128", "&127)*a.m/128", "DD==3 ? 8 : 16"]:
    assert txt.count(tok) == 1, "格数相关标记异常: %s (%d)" % (tok, txt.count(tok))
assert "!(FP16 && DD == 2)" in txt

io.open(p, "w", encoding="utf-8", newline="").write(txt)
raw = io.open(p, "rb").read()
assert b"\r\n" not in raw
print("md5  =", hashlib.md5(raw).hexdigest().upper())
print("字节 =", len(raw), "(v722 = 158102, Δ=%+d)" % (len(raw) - 158102))
