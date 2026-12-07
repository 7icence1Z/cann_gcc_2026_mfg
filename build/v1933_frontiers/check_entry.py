# -*- coding: utf-8 -*-
"""v1933-us4-direct-entry 本地可做的**入口快路**自检（真机/编译面本机做不了，见 NOTES §5）。

用法：
    $env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'; python -X utf8 -B build\\v1933_frontiers\\check_entry.py

它验四类东西，全部是**本机可判**的：
  A. 边界/编码：四个文件 LF-only、三个非入口文件与父包逐字节相同、CORE 段逐字节相同、
     与父包的差异**全部落在入口区**（> CORE-END）。
  B. 分区算术：快路 q0/q1 = m*bid/bn 的划分性质（Σnq == m、nq <= 4 @ m=75/bn=20 …）。
  C. 对齐算术：为什么快路必须判 `out & 63`，而 `& 31` 不够（row0 尾 / row1 头同处一条 64 B 行）。
  D. 闸蕴含：把 `RadiusSmallDirect` 的 fail-closed 闸逐条重写成 Python，对形状网格验证
     「entry 快路闸 ⇒ RadiusSmallDirect 必过」，即快路上 `if (hit)` 不会是 false 的兜底成本。
"""
import pathlib
import random
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
PKG = ROOT / "ops" / "radius" / "v1933-us4-direct-entry"
PAR = ROOT / "ops" / "radius" / "v1923-dma-tiling"
CORE_BEGIN, CORE_END = 59, 2240          # 1-based，raw-LF 口径

fails = []


def ck(name, cond, detail=""):
    print(("  OK   " if cond else "  FAIL ") + name + (("   " + detail) if detail else ""))
    if not cond:
        fails.append(name)


print("== A. 边界 / 编码 / 差异落点 ==")
src = (PKG / "op_kernel" / "radius.cpp").read_bytes()
par = (PAR / "op_kernel" / "radius.cpp").read_bytes()
ck("A1 v1933 radius.cpp 无 CR", b"\r" not in src)
ck("A1 v1923 radius.cpp 无 CR（父包对照）", b"\r" not in par)
for rel in ("op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h", "op_host/radius.cpp"):
    a = (PKG / rel).read_bytes()
    b = (PAR / rel).read_bytes()
    ck("A2 %s 与父包逐字节相同" % rel, a == b, "(%d B)" % len(a))
    ck("A2 %s 无 CR" % rel, b"\r" not in a)

sl = src.split(b"\n")
pl = par.split(b"\n")
ck("A3 CORE 段逐字节相同（L%d..L%d）" % (CORE_BEGIN, CORE_END),
   b"\n".join(sl[CORE_BEGIN - 1:CORE_END]) == b"\n".join(pl[CORE_BEGIN - 1:CORE_END]))

import difflib
sm = difflib.SequenceMatcher(None, par.split(b"\n"), src.split(b"\n"), autojunk=False)
changed = []
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag in ("replace", "insert", "delete"):
        changed.append((tag, i1 + 1, i2, j1 + 1, j2))
min_line = min((t[1] for t in changed), default=10 ** 9)
max_line = max((t[4] for t in changed), default=0)
ck("A4 差异全部落在入口区（首变行 %d > CORE-END %d）" % (min_line, CORE_END), min_line > CORE_END,
   "共 %d 个 hunk / 末变行 %d" % (len(changed), max_line))

# 入口关键 token（防"生成器改错/退化成空 hunk"）
need = [b"if constexpr (SMALL_US)", b"RadiusSmallDirect<3, true>", b"RadiusSmallDirect<2, false>",
        b"RadiusSmallDirect<3, false>", b"RadiusSmallDirect<2, true>",
        b"(tvBx == 1u) && (tvBy == 1u)", b"(tvSpin == 0u)", b"(tvN >= 64u) && (tvN <= 2048u)",
        b"(tvK > 0u) && (tvK <= 64u) && ((tvK & 7u) == 0u)",
        b"(reinterpret_cast<uint64_t>(out) & 63ULL) == 0ULL",
        b"(reinterpret_cast<uint64_t>(x) & 31ULL) == 0ULL",
        b"nq <= 16 && nq * fk <= 1024", b"fa.o1 = fa.o0 + ze;"]
for t in need:
    ck("A5 入口含 " + t.decode(), t in src)
ck("A6 只调用一次 RadiusSmallDirect 家族（入口 4 处 = 2 dtype x 2 DD）",
   src.count(b"RadiusSmallDirect<") == par.count(b"RadiusSmallDirect<") + 4)

print("== B. 分区算术（q0/q1 = m*bid/bn）==")
def part(m, bn):
    return [m * (i + 1) // bn - m * i // bn for i in range(bn)]
ck("B1 Σnq == m（m=1..512, bn=1..40 全网格）",
   all(sum(part(m, bn)) == m for m in range(1, 513) for bn in range(1, 41)))
random.seed(1933)
pairs = [(random.randint(1, 2000), random.randint(1, 48)) for _ in range(2000)]
ck("B2 随机 2000 组 (m<=2000, bn<=48) Σnq == m", all(sum(part(m, bn)) == m for m, bn in pairs))
judge_m, judge_bn = 75, 20                      # c1/c7：m=75（TP1 签名 M*K=2400, k=32）· blockDim 钳到 20
nq75 = part(judge_m, judge_bn)
ck("B3 c1/c7 形状 m=75/bn=20 每核 nq = %s ⇒ max nq = %d <= 16" % (sorted(set(nq75)), max(nq75)),
   max(nq75) <= 16)
ck("B4 c1/c7 上 nq*k <= 1024（k=32 时 max %d）" % (max(nq75) * 32), max(nq75) * 32 <= 1024)
big = [(m, bn) for m in range(1, 4097) for bn in (16, 20, 40) if max(part(m, bn)) > 16]
ck("B5 nq>16 的形状确实存在（⇒ 必须留落回）", len(big) > 0, "例：m=%d,bn=%d" % big[0] if big else "")

print("== C. 对齐算术：为什么快路判 out&63 而不是 &31 ==")
def row_share(out_off, k, e, m):
    """返回是否存在**两个核**分别写同一条 64 B 行（row0 尾 / row1 头 或 相邻核）。"""
    # 快路写范围：row0 与 row1 都是整行 [q0*k, q1*k)，按 q 分核
    bad = []
    for bn in (20,):
        for bid in range(bn):
            q0, q1 = m * bid // bn, m * (bid + 1) // bn
            for row, base in ((0, 0), (1, e)):
                s0, s1 = base + q0 * k, base + q1 * k
                # 槽 → 绝对字节：out_off + 8*s；64 B 行 = 8 槽（起始相位 out_off）
                lo = (out_off + 8 * s0) // 64
                hi = (out_off + 8 * s1 - 1) // 64
                for ln in range(lo, hi + 1):
                    bad.append((ln, bid))
    from collections import defaultdict
    own = defaultdict(set)
    for ln, bid in bad:
        own[ln].add(bid)
    return [ln for ln, s in own.items() if len(s) > 1]

for k in (8, 32, 64):
    e = 75 * k
    ck("C1 off=0, k=%2d ⇒ 无 64 B 行被两核写" % k, row_share(0, k, e, 75) == [])
    ck("C2 off=32, k=%2d ⇒ **存在** 共享 64 B 行（&31 放行会撞车）" % k, len(row_share(32, k, e, 75)) > 0,
       "共 %d 条" % len(row_share(32, k, e, 75)))
ck("C3 off=0 时快路每核写的槽段是 64 B（8 槽）整数倍 ⇒ 起点 32 B 对齐",
   all((8 * (75 * b // 20) * k) % 32 == 0 for k in (8, 32, 64) for b in range(20)))

print("== D. 闸蕴含：entry 快路闸 ⇒ RadiusSmallDirect 必过 ==")
def small_direct_guard(bx, by, n, k, nq, r, r2, out_off, x_off):
    return (bx == 1) and 64 <= n <= 2048 and 0 < k <= 64 and (k % 8) == 0 \
        and 0 < nq <= 16 and r > 0 and r2 <= 3.402823466e38 \
        and (out_off % 32) == 0 and (out_off % 64) == 0

def entry_gate(bx, by, n, k, nq, r, r2, out_off, x_off, spin, d):
    return (bx == 1 and by == 1 and spin == 0 and 64 <= n <= 2048 and 0 < k <= 64 and k % 8 == 0
            and d in (2, 3) and r > 0 and r2 <= 3.402823466e38
            and out_off % 64 == 0 and x_off % 32 == 0 and 1 <= nq <= 16 and nq * k <= 1024)

ok = True
for n in (64, 100, 1024, 2048):
    for k in (8, 16, 32, 64):
        for d in (2, 3):
            for nq in range(1, 17):
                for out_off in (0, 64, 128):
                    if entry_gate(1, 1, n, k, nq, 1.0, 1.0, out_off, 0, 0, d):
                        ok = ok and small_direct_guard(1, 1, n, k, nq, 1.0, 1.0, out_off, 0)
ck("D1 全网格上 entry 闸 ⇒ RadiusSmallDirect 闸", ok)
ck("D2 反例守卫：by>1 不进快路", not entry_gate(1, 2, 1024, 32, 3, 1.0, 1.0, 0, 0, 0, 2))
ck("D3 反例守卫：bx>1 不进快路", not entry_gate(3, 1, 1024, 32, 3, 1.0, 1.0, 0, 0, 0, 2))
ck("D4 反例守卫：r=0 不进快路（契约整段 -1 留给原路）",
   not entry_gate(1, 1, 1024, 32, 3, 0.0, 0.0, 0, 0, 0, 2))
ck("D5 反例守卫：k=96 不进快路", not entry_gate(1, 1, 1024, 96, 3, 1.0, 1.0, 0, 0, 0, 2))

print("")
print("RESULT:", "PASS" if not fails else ("FAIL（%d 项）" % len(fails)))
sys.exit(0 if not fails else 1)
