# -*- coding: utf-8 -*-
"""建 v723-qcells-cells32 = v722（v648 + 新臂）之上两处改动。

变量 A（修 v722 实测的伤害）：调用点加 `!(FP16 && DD == 2)` ⇒ 把 **c3**（fp16/D=2/单批）排除。
    v722 真机：c3 67.969 → 168.000 µs（+147%，逐格 −17.1）；c4 −18%、c5 −39%、c6 校正窗口后 ~−4%。
    排除后 c3 回到 v648 路径（逐字节），c4（fp32/D=2 不在排除条件里）、c5（fp16/D=3）不受影响。
变量 B（成本模型）：格数 128 → 32。
    新臂的固定工作量 = `cells × n`（盒测试，每格全量点重扫）；精确判定量 = `m·n/cells²`。
    ⇒ `T ≈ A·cells·n + B·m·n/cells²`，极小点 `cells = (2·m·B/A)^(1/3)`；
       c5 `m≈5.1e3` ⇒ 22、c4 `m` 更大 ⇒ 30~40、（量化到 2 的幂）**32**。
       128 格时代 c5：`128n + m·n/16384 ≈ 128n`；32 格：`32n + m·n/1024 ≈ 37n` ⇒ **再省约 3.5 倍**。
    格数只是"把空间切粗"，每个 (query, point) 对仍然恰好落在一个格里、只被精确判一次 ⇒ **语义与格数无关**。
"""
import io, os, shutil, hashlib

SRC = r"ops\radius\v722-qcells-arm"
DST = r"ops\radius\v723-qcells-cells32"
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

# ---------- 变量 A：排除 fp16/D=2（c3） ----------
OLD_CALL = ("    if (a.bx == 1 && a.by == 1 &&\n"
            "        RadiusQueryCells<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }")
NEW_CALL = ("    //   [v723 · 变量 A] `!(FP16 && DD == 2)`：v722 实测这条臂把 c3（fp16/D=2/单批）\n"
            "    //   从 67.969 拖到 168.000 µs（+147%），而 c4（fp32/D=2）与 c5（fp16/D=3）都赚\n"
            "    //   ⇒ 按「形状」排除，不按格号硬编码。\n"
            "    if (a.bx == 1 && a.by == 1 && !(FP16 && DD == 2) &&\n"
            "        RadiusQueryCells<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }")
assert txt.count(OLD_CALL) == 1, "调用锚点命中 %d 次" % txt.count(OLD_CALL)
txt = txt.replace(OLD_CALL, NEW_CALL)

# ---------- 变量 B：格数 128 → 32 ----------
OLD_W = "    const int width[3]={DD==3 ? 8 : 16, DD==3 ? 4 : 8, DD==3 ? 4 : 1};"
NEW_W = ("    //   [v723 · 变量 B] 128 → 32 格（D=2: 8×4×1=32；D=3: 4×4×2=32）。\n"
         "    //   固定量 `cells*n` 与精确量 `m*n/cells^2` 的极小点 ≈ (2*m*B/A)^(1/3) ≈ 22~40。\n"
         "    const int width[3]={DD==3 ? 4 : 8, DD==3 ? 4 : 4, DD==3 ? 2 : 1};")
assert txt.count(OLD_W) == 1, "width 锚点命中 %d 次" % txt.count(OLD_W)
txt = txt.replace(OLD_W, NEW_W)

OLD_L = "    for (int cell=0; cell<128; ++cell) {"
NEW_L = "    for (int cell=0; cell<32; ++cell) {"
assert txt.count(OLD_L) == 1
txt = txt.replace(OLD_L, NEW_L)

OLD_T = "        int64_t ticket=((cell*53)&127)*a.m/128;"
NEW_T = "        int64_t ticket=((cell*53)&31)*a.m/32;"
assert txt.count(OLD_T) == 1
txt = txt.replace(OLD_T, NEW_T)

# width 的乘积必须等于格数
import re
m = re.search(r"const int width\[3\]=\{([^}]*)\};", txt)
assert m, "找不到 width"
print("width 表达式:", m.group(1))

io.open(p, "w", encoding="utf-8", newline="").write(txt)
raw = io.open(p, "rb").read()
assert b"\r\n" not in raw
print("md5  =", hashlib.md5(raw).hexdigest().upper())
print("字节 =", len(raw), "(v722 = 158102, Δ=%+d)" % (len(raw) - 158102))
for tok, want in [("cell<32", 1), ("&31", 1), ("a.m/32", 1), ("!(FP16 && DD == 2)", 1)]:
    print("  %-22s 出现 %d 次（期望 %d）" % (tok, txt.count(tok), want))
