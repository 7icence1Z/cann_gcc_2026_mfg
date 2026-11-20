# -*- coding: utf-8 -*-
"""[v193/v194] 补完「批内坐标系」这条轴：row0 是否也是批内号。

背景：
  * v191（只把 row1 改成 `j - px[b]`）真机 = 0.45 ⇒ 单改 row1 不成立。
  * 但题面 L254 括号「同一 batch 内即 j = i - ptr_x[b]」同时暗示**两个方向**：
        row0 = i - ptr_y[b]、row1 = j - ptr_x[b]
    v191 只测了 row1 这一半，row0 这一半**从未被试过**。
  * 这两格在用例 1 上按构造隐形：By==1 ⇒ b==0 ⇒ 偏移取 0（被 `b > 0` 门控）
    ⇒ 已 Pass 的用例 1 逐位不变，不可能被伤。

两格：
  v193-localboth : row0 = i - py[b] 且 row1 = j - px[b]   （完整局部坐标系）
  v194-localrow0 : 只 row0 = i - py[b]，row1 保持全局 j     （只测 row0）

读法（预登记，M=75、E=2400、每查询填满 32）：
  * 若 golden 真是完整局部坐标系 ⇒ v193 = 1.0
  * 若 v193 ≈ 0.15 ⇒ 只对 py[b]==0 的那批查询对，局部坐标系否
  * v194 ≈ v191 量级（0.4~0.5）⇒ row0 也是全局 i，整条"坐标轴"彻底钉死
"""
import io, os, shutil

ROW0_OLD = "                    o0[slot + cnt] = i;"
ROW0_NEW = "                    o0[slot + cnt] = i - yj0;"
CALL_OLD = "        RadiusScanQuery<DD, FP16>(i, xb, xe, yb, xj0, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);"
CALL_NEW = """        // [v193/v194] row0 的批基址：同样只对 b>0 生效 ⇒ 用例 1(b==0) 逐位不变
        const int64_t yj0 = (b > 0 && b < a.by) ? a.py[b] : 0;
        RadiusScanQuery<DD, FP16>(i, xb, xe, yb, xj0, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1, yj0);"""


def build(src, dst, *, local_row1):
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    kp = os.path.join(dst, "op_kernel", "radius.cpp")
    k = io.open(kp, encoding="utf-8").read()

    # 1) 签名末尾加 yj0
    sig_old = """                                       __gm__ int64_t *o0, __gm__ int64_t *o1) {"""
    sig_new = """                                       __gm__ int64_t *o0, __gm__ int64_t *o1,
                                       int64_t yj0) {"""
    assert k.count(sig_old) == 1, "签名锚点 %d" % k.count(sig_old)
    k = k.replace(sig_old, sig_new)

    # 2) 调用点加 yj0（v191 已有 xj0）
    assert k.count(CALL_OLD) == 1, "调用锚点 %d" % k.count(CALL_OLD)
    k = k.replace(CALL_OLD, CALL_NEW)

    # 3) 5 处 row0 减去 yj0
    assert k.count(ROW0_OLD) == 5, "row0 写点 %d 处（期望 5）" % k.count(ROW0_OLD)
    k = k.replace(ROW0_OLD, ROW0_NEW)

    # 4) row1：v193 保留 v191 的局部号；v194 必须还原成全局 j
    if not local_row1:
        for u in (0, 1, 2, 3):
            o = "                    o1[slot + cnt] = (j + %d) - xj0;" % u
            n = "                    o1[slot + cnt] = j + %d;" % u
            assert k.count(o) == 1, "row1 u=%d 锚点 %d" % (u, k.count(o))
            k = k.replace(o, n)
        o = "                    o1[slot + cnt] = j - xj0;"
        n = "                    o1[slot + cnt] = j;"
        assert k.count(o) == 1
        k = k.replace(o, n)

    assert "o1[slot + c] = -1;" in k
    io.open(kp, "w", encoding="utf-8", newline="\n").write(k)
    print("已生成", dst, "（row1 局部=%s）" % ("是" if local_row1 else "否"))


if __name__ == "__main__":
    build("ops/radius/v191-localj", "ops/radius/v193-localboth", local_row1=True)
    build("ops/radius/v191-localj", "ops/radius/v194-localrow0", local_row1=False)
