# -*- coding: utf-8 -*-
"""由 v277-row0minus 派生 v278-portfolio：探针从"每槽写常量"改成"按查询分组写 4 个候选值"。

唯一语义改动是 `if (probe)` 分支里的那一行循环；为了让分组与候选值可算，
`RadiusScanQuery` 多收两个参数（`m`、`bb`），调用处多传 `a.m, b`。
其余（扫描、槽基址、补空、host、两个 tiling 头、CMake）逐字节不动。
"""

import hashlib
import shutil
from pathlib import Path

ROOT = Path(r"D:\cann_gcc_2026_mfg")
SRC = ROOT / "ops/radius/v277-row0minus"
DST = ROOT / "ops/radius/v278-portfolio"
KER = "op_kernel/radius.cpp"

if DST.exists():
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

p = DST / KER
raw = p.read_bytes()
assert b"\r" not in raw, "CRLF/CR 出现"
text = raw.decode("utf-8")


def once(old, new, tag):
    global text
    n = text.count(old)
    assert n == 1, (tag, n)
    text = text.replace(old, new)


# ---- 1. 文件头注释：把 v277 那 5 行整段换掉 ----
HEAD_START = "// ★ [v277] 相对 v276-zzprobe"
a = text.index(HEAD_START)
b = text.index("必然也被本探针计到）。", a) + len("必然也被本探针计到）。")
head_old = text[a:b]
assert head_old.count("\n") == 4, head_old.count("\n")
HEAD_NEW = """// ★ [v278] 相对 v277-row0minus（第 50 炮）的**唯一语义改动**：`if (probe)` 分支里的那一行循环，
//   从"每槽写常量 (-1,-2)"改成"按查询分组写 4 个候选值、row1 恒 -2"。
//   为了让候选值可算，`RadiusScanQuery` 多收 `m`（查询总数）与 `bb`（批号）两个参数，
//   调用处多传 `a.m, b`；其余（扫描、槽基址 i*k、补空范围、host、两个 tiling 头、CMake）逐字节不动。
//   ⇒ 探针读数 = Σ_g #{该组槽里 golden 的 row0 恰等于该组候选值} / (2E)，**按幅度归因**。
//   前提 R1/R2 同 v277：-2 与 -3 都不在 golden 的值域内 ⇒ row1 一项恒 0、未命中槽不误命中。"""
text = text[:a] + HEAD_NEW + text[b:]

# ---- 2. probe 成员注释 ----
i = text.index("    bool probe = false;  // [v277]")
j = text.index("\n", text.index("后项按前提 R1 恒 0", i)) + 1
text = (text[:i]
        + "    bool probe = false;  // [v278] 组合探针：true ⇒ 按查询分组写 4 个候选值到 row0、row1 恒 -2\n"
        + "                         //   ⇒ 读数 = Σ_g #{golden row0 == 该组候选} / (2E)（按幅度归因，见 NOTES §3）\n"
        + text[j:])

# ---- 3. 探针块注释（从 [v277] 标记到 `if (probe) {`）----
i = text.index("    // [v277] row0=-1 探针：")
j = text.index("    if (probe) {", i)
BODY = """    // [v278] 组合探针（portfolio）：命中/空槽的**原有写法全部作废**，每个槽写成 (v_g, -2)。
    //   分组：g = (i * 16) / m（连续切、每组大小与 m 无关：8/16、4/16、2/16、2/16）。
    //     g <  8（1/2）：v = j            —— 候选①：row0 存的是邻居号（未命中槽写 -3，永不命中）
    //     g < 12（1/4）：v = py[b]       —— 候选②：row0 存的是批起点（seg 关时 yb == 0）
    //     g < 14（1/8）：v = i*k + c     —— 候选③：row0 存的是槽扁平号
    //     g >=14（1/8）：v = b           —— 候选④：row0 存的是批号
    //   ⇒ matched = Σ_g #{该组槽里 golden row0 == 该组候选}（row1 恒 -2，前提 R1 ⇒ 永不命中）。
    //   归因靠**幅度**：若某候选就是残量 values，则它贡献 size_g/2 × 0.35（见 NOTES §3 表），
    //   四档 0.0875 / 0.0437 / 0.0219 / 0.0219 两两可分（地板 = 4 槽 = 0.0125）。
    //   污染：j / py[b] / b 都是合法索引 ⇒ 可能偶然命中；③ i*k+c 基本越界（i>0 时 ≥ m）⇒ 零污染。
    //   反混叠：`v == i` 的槽一律改写 -3 —— 那正是已知"golden row0 == i"的 0.65E，
    //     **不参与归因**（否则 `j == i` 的自命中会把 ① 组假点亮到 0.1625，读数不可解释）。
    //   用例 1 安全：门控把它关掉，走 v218 原路径（已 Pass 60+ 次）。
"""
text = text[:i] + BODY + text[j:]

# ---- 4. 探针循环体 ----
OLD_LOOP = "        for (int64_t c = 0; c < k; ++c) { o0[slot + c] = -1; o1[slot + c] = -2; }"
NEW_LOOP = """        int64_t g = (i * 16) / (m > 0 ? m : 1);
        if (g < 0) { g = 0; }
        if (g > 15) { g = 15; }
        for (int64_t c = 0; c < k; ++c) {
            const int64_t jj = o1[slot + c];        // 扫描阶段写进去的邻居号（未命中槽 = -1）
            int64_t v = -3;                          // -3 不在 [-1, n) ⇒ 该槽必然不命中
            if (g < 8) {
                v = (jj >= 0) ? jj : -3;             // ① 邻居号
            } else if (g < 12) {
                v = yb;                              // ② 批起点 py[b]
            } else if (g < 14) {
                v = i * k + c;                       // ③ 槽扁平号
            } else {
                v = bb;                              // ④ 批号
            }
            if (v == i) { v = -3; }                  // 与"已知的 row0==i"重合的槽不参与归因
            o0[slot + c] = v;
            o1[slot + c] = -2;
        }"""
once(OLD_LOOP, NEW_LOOP, "probe loop")

# ---- 5. 签名 + 调用处 ----
once("void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_t yb,",
     "void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_t yb,\n"
     "                     int64_t m, int64_t bb,", "signature")
once("RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x,",
     "RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.m, b, a.x,", "call site")

# ---- 写出并体检 ----
ctrl = [c for c in text if ord(c) < 0x20 and c not in "\n\t"]
assert not ctrl, "控制字符"
assert "o0[slot + c] = -1; o1[slot + c] = -2;" not in text, "旧循环残留"
assert "probe = !(" in text, "门控被动了"
assert text.count("int64_t v = -3;") == 1
p.write_bytes(text.encode("utf-8"))

# ---- NOTES.md 以 build 侧为源（copytree 会把它覆盖成 v277 的）----
shutil.copyfile(str(ROOT / "build/cov278/NOTES_278.md"), str(DST / "NOTES.md"))

print("v278 kernel:", len(p.read_bytes()), "B")
for f in sorted(DST.rglob("*")):
    if f.is_file():
        print("  %-34s %6d  %s" % (f.relative_to(DST).as_posix(), f.stat().st_size,
                                   hashlib.md5(f.read_bytes()).hexdigest()[:8]))
print("PROBE: v277 wrote constant (-1,-2); v278 writes 4 grouped candidates, row1 still -2 -> OK")
