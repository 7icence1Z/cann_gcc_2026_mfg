# [v2609-c3fast] 机制 2：3×3 池安全闸（fail-closed 回退 RadiusGridScan）
# 依据：CSR 邻域只用 3×3 格（haloG=false 档，本包 L5067/5112 分支）⇒ 球必须落在 3×3 盒内。
#   臂内 L4656 已把格边长夹到 `c >= a.r`（构造性保证 h >= r），本闸在它之上再留 25% 余量：
#   要求 `r <= 0.75 * cs[d]`，任一维不满足 ⇒ 40 核一致 `return false`（= 退回 GridScan）。
#   判据只读全局 bbox（gmn/gmx，sync#1 后的 40 行归约结果）⇒ 与 bid 无关 ⇒ 40 核必然一致，不会挂死。
import io
import sys

P = "ops/radius/v2609-c3fast/op_kernel/radius.cpp"
OLD = """    if (DD == 2) { gn[2] = 1; cs[2] = 1.0f; iv[2] = 1.0f; }   // \u53ea\u5728 D=2 \u65f6\u5360\u4f4d\uff0cD=3 \u4fdd\u7559\u771f\u7f51\u683c
    PipeBarrier<PIPE_ALL>();
    syncAll();                                    // #1b
    if (bad) { return false; }                    // \u9000\u5316\u7f51\u683c\uff1a40 \u6838\u4e00\u81f4\u56de\u9000
"""
NEW = """    if (DD == 2) { gn[2] = 1; cs[2] = 1.0f; iv[2] = 1.0f; }   // \u53ea\u5728 D=2 \u65f6\u5360\u4f4d\uff0cD=3 \u4fdd\u7559\u771f\u7f51\u683c
    // [v2609] 3\u00d73 \u6c60\u5b89\u5168\u95f8\uff1a\u7403\u5fc5\u987b\u843d\u5728 3\u00d73 \u683c\u76d2\u5185 \u21d4 r <= 0.75*cs[d]\uff08cs \u5df2\u88ab L4656 \u5939\u5230 >= r\uff09
    bool rSafe = true;
    for (int32_t d = 0; d < DD; ++d) { if (!(a.r <= 0.75f * cs[d])) { rSafe = false; } }
    PipeBarrier<PIPE_ALL>();
    syncAll();                                    // #1b
    if (bad || !rSafe) { return false; }          // \u9000\u5316\u7f51\u683c / r \u8fc7\u5927\uff1a40 \u6838\u4e00\u81f4\u56de\u9000
"""


def main():
    t = io.open(P, encoding="utf-8", newline="").read()
    n = t.count(OLD)
    if n != 1:
        raise SystemExit("anchor hits %d (expect 1)" % n)
    io.open(P, "w", encoding="utf-8", newline="\n").write(t.replace(OLD, NEW))
    print("PATCH guard OK")


if __name__ == "__main__":
    sys.exit(main())
