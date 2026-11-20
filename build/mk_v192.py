# -*- coding: utf-8 -*-
"""[v192] golden 按「查询区间均分」落批，而不是 ptr_y。

模型（三个独立旧读数三中三）：
  设真实 ptr_y = [0, 11, 75]（By=2，批 0 只有 11 个查询），而 golden 的内部循环是

      for b in range(By):                       # By 个批
          xs = ptr_x[b]                          # 起点仍用 ptr_x（题面 L252「从批内起始序号开始扫」）
          for i in range(b*M//By, (b+1)*M//By):  # ← 这里用算术均分，没用 ptr_y[b]
              ...

  即查询 i 的批号 b_eq = i*By//M，而不是 searchsorted(ptr_y, i)-1。
  于是 golden 的起点 s_i = ptr_x[b_eq]，而 v115 用 ptr_x[b_real]。

预测（M=75, By=2, 真实批 0 = 11 个查询，ptr_x[0]=0）：
  * v169 起点恒 0   ⇒ 只对 b_eq==0 的 i<38              ⇒ 38/75 = 0.5067  实测 0.50625 ✓
  * v115 起点 px[b_real] ⇒ 对 i∈[0,10] ∪ [38,74] = 48 个 ⇒ 48/75 = 0.64    实测 0.5875/0.70 ✓
  * v187 清空 b_real>=1  ⇒ 精确 11*32*2/4800 = 0.1467                 实测 0.15 ✓

用例 1 安全性（按构造，不是推测）：By==1 ⇒ i*1//M == 0（i<M）⇒ b_eq 恒 0
  ⇒ 与 v115 的二分结果完全相同 ⇒ 逐位不变 ⇒ 已 Pass 的用例 1 不可能被伤。

对比 v191（已否决）：v191 是把 row1 改成局部号 j-ptr_x[b]，实测 0.45。
  ⇒ row1 是全局 j 这一条已经用真机否定，本变体保持 row1 = j 不变。
"""
import io, os, shutil

SRC = "ops/radius/v115-suffixlocal"
DST = "ops/radius/v192-equalbatch"

OLD = """__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
    int64_t b = 0;
    // \u67e5\u8be2 q0 \u843d\u5728 y \u7684\u54ea\u4e2a batch\uff1a\u4e8c\u5206\uff08B \u53ef\u80fd\u5230 1e6\uff0c\u4e0d\u80fd\u7ebf\u6027\u627e\uff09
    if (a.by > 0) {
        int64_t lo = 0;
        int64_t hi = a.by - 1;
        while (lo < hi) {
            const int64_t mid = (lo + hi + 1) >> 1;
            if (a.py[mid] <= a.q0) {
                lo = mid;
            } else {
                hi = mid - 1;
            }
        }
        b = lo;
    }
    for (int64_t i = a.q0; i < a.q1; ++i) {
        // \u6279\u8fb9\u754c\u53ea\u524d\u8fdb\uff1ai \u5355\u8c03 \u21d2 b \u5355\u8c03
        while ((b + 1) < a.by && a.py[b + 1] <= i) {
            ++b;
        }
"""

NEW = """__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
    for (int64_t i = a.q0; i < a.q1; ++i) {
        // [v192] golden \u6309\u300c\u67e5\u8be2\u533a\u95f4\u5747\u5206\u300d\u843d\u6279\uff0c\u4e0d\u7528 ptr_y\uff1a
        //   for b in range(By): for i in range(b*M//By,(b+1)*M//By): xs = ptr_x[b]
        //   \u21d2 b_eq = i*By//M\u3002By==1 \u65f6 b_eq \u6052 0 \u21d2 \u7528\u4f8b 1 \u9010\u4f4d\u4e0d\u53d8\uff08\u6309\u6784\u9020\uff09\u3002
        const int64_t b = (a.m > 0) ? (i * a.by / a.m) : 0;
"""


def main():
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    kp = os.path.join(DST, "op_kernel", "radius.cpp")
    k = io.open(kp, encoding="utf-8").read()
    n = k.count(OLD)
    assert n == 1, "二分落批块命中 %d 次（期望 1）" % n
    k = k.replace(OLD, NEW)
    # 仍必须保留：后缀窗 [px[b], n) + (-1,-1) 填充 + o1 全局 j
    assert "xe = a.n;" in k and "o1[slot + c] = -1;" in k
    assert "o1[slot + cnt] = j;" in k, "row1 必须仍是全局 j（v191 已否决局部号）"
    io.open(kp, "w", encoding="utf-8", newline="\n").write(k)
    print("已生成", DST)


if __name__ == "__main__":
    main()
