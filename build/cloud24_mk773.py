# -*- coding: utf-8 -*-
"""v773-gridhoist = v735 + only the grid-arm half of v772 (cells-arm hunks dropped).

依据（v772 判题读数）：同样的指令外提让 c6 425.4 -> 400.916（−5.8%，本格历史最好），
而 cells 臂两处（`RadiusCellExact` 的 `i*a.k` 与尾部回填）读数逐字节不动（c5 312.712 -> 313.052）、
c4 还在噪声里（636.3 -> 660.2）。⇒ 只留起作用的那一半，cells 臂逐字回 v735，风险面减半。
"""
import hashlib
import pathlib
import shutil

SRC = pathlib.Path("ops/radius/v735-qcells-ncby-n")
DST = pathlib.Path("ops/radius/v773-gridhoist")

if DST.exists():
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

kp = DST / "op_kernel/radius.cpp"
raw = kp.read_bytes()
assert b"\r\n" not in raw
lines = raw.decode("utf-8").split("\n")


def show(n):
    return lines[n - 1]


assert "(qbase + q) * kk + cntq" in show(1312), show(1312)
assert "for (int64_t r = 0; r < nh && cntq < kk; ++r)" in show(1307), show(1307)
assert "(qbase + q) * kk + cntq" in show(1338), show(1338)
assert "const float yy2 = (DD == 3) ? qy2.GetValue((uint32_t)q) : 0.0f;" in show(1267), show(1267)

A1 = """
                // [v773 · 本包唯一变量] 行基址/查询号提到命中循环外：原来**每命中**都要重算
                //   `(qbase + q) * kk`（一次 int64 乘）和 `qbase + q`（v772 判题 c6 −5.8% 的就是这一处）。
                const int64_t qi   = qbase + q;
                const int64_t qrow = qi * kk;"""

SPLIT_A = """                    if (a.ignSame) {
                        for (int64_t r = 0; r < nh && cntq < kk; ++r) {
                            const int64_t g = nbase + (int64_t)(sel.GetValue((uint32_t)r) / (int32_t)(DD * 4));
                            if (g == qi) { continue; }
                            RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1);
                            ++cntq;
                        }
                    } else {
                        for (int64_t r = 0; r < nh && cntq < kk; ++r) {
                            const int64_t g = nbase + (int64_t)(sel.GetValue((uint32_t)r) / (int32_t)(DD * 4));
                            RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1);
                            ++cntq;
                        }
                    }"""

SPLIT_B = """                        if (a.ignSame) {
                            for (int64_t r = 0; r < nh && cntq < kk; ++r) {
                                const int64_t g = nbase + (int64_t)(sel.GetValue((uint32_t)r) / (int32_t)(DD * 4));
                                if (g == qi) { continue; }
                                RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1);
                                ++cntq;
                            }
                        } else {
                            for (int64_t r = 0; r < nh && cntq < kk; ++r) {
                                const int64_t g = nbase + (int64_t)(sel.GetValue((uint32_t)r) / (int32_t)(DD * 4));
                                RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1);
                                ++cntq;
                            }
                        }"""

for lo, hi, text in [(1335, 1341, SPLIT_B), (1307, 1315, SPLIT_A), (1268, 1267, A1)]:
    lines[lo - 1:hi] = text.split("\n")

out = "\n".join(lines)
assert "\r\n" not in out
kp.write_bytes(out.encode("utf-8"))

new = kp.read_bytes()
for f in ("op_host/radius.cpp", "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h"):
    assert (DST / f).read_bytes() == (SRC / f).read_bytes(), f
print("kernel bytes: %d -> %d (%+d)" % (len(raw), len(new), len(new) - len(raw)))
print("kernel md5  :", hashlib.md5(new).hexdigest().upper())

notes = """# v773-gridhoist

- **血统**：`v735-qcells-ncby-n`（内核 md5 `DEDA94B5A45279914314F687E144A922`，160 736 B）。
  只改 `op_kernel/radius.cpp`，其余三个文件逐字节不动（脚本 assert）。
- **唯一变量**：grid 臂 `RadiusGridScan` 两处命中循环里
  ① `(qbase + q) * kk`（每命中一次 int64 乘）与 `qbase + q` 外提为 `qrow` / `qi`；
  ② `a.ignSame && g == qbase + q` 拆成两支特化循环（先判运行时常量，再单判 `g == qi`）。
- **与 v772 的关系**：v772 是「grid 臂 + cells 臂」两处同机制。判题读数：grid 那半让
  **c6 425.4 → 400.916（−5.8%，c6 历史最好）**；cells 那半**读数逐字节不动**（c5 312.712 → 313.052，
  c4 636.3 → 660.2 还在 c4 的 ±5% 跨发噪声内）⇒ 本包只留起作用的一半，cells 臂逐字回 v735。
- **为什么不是已闭方向**：§0.5 全表不涉及；属 §0.5 第 5 条「纯删已执行指令」（v648 −27 B 的体例）。
  不新增 UB 槽、不改排布、不新增 API ⇒ 按 v772 实测「µs 格不付字节体积税」也不该动 µs 四格。
- **预登记判据**：8/8 Pass、precision 全 1；**c6 ≤ 405 µs**（即复现 v772 的 −5.8%）算兑现；
  c4/c5 必须落回 v735 区间（c4 ≤ 650、c5 ≤ 316）；µs 四格不许比 v735 差 > 2%。
- **反证条件**：c6 回到 423 以上（说明 v772 的 c6 是窗口运气）⇒ 该机制作废，回 v735。
- **sid**：发炮后回填 `build/shotlog.tsv`。
"""
(DST / "NOTES.md").write_text(notes, encoding="utf-8", newline="\n")
print("ok")
