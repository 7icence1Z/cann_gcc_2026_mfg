import io
p = "ops/radius/v126-localgate/NOTES.md"
t = io.open(p, encoding="utf-8").read()
t += """
## 预期与读法（S5）
- **c1**：逐位等同 v84 ⟹ 预期仍 Pass，时间 42~56 µs 区间（v84 47.0 / v120 42.6 同一量级）。
- **c2**：三种可能
  | 读数 | 含义 | 下一步 |
  |---|---|---|
  | **Pass（prec 1）** | 契约字面版命中 | 立刻转 c3–c8 健壮性（首次执行，TLE/大 shape 是主风险） |
  | 0.45~0.60 | 剔除轴也是负的（与 v114/v97 同向） | 剔除轴关闭，转窗右端长度 |
  | ≈0.66875（与 v84 同） | 用例 2 的 `bx==by`，闸没开 ⟹ 本枪等于 v84 重放 | 说明 `bx!=by` 那条探针记错了，重查 |
- **c3–c8**：仍是 Skipped（c2 不过就跳）。
- 注意：本枪 c1 与 v84 逐位相同，所以若 c1 掉 Pass 则一定是编译期问题（不是语义），先查包。
"""
io.open(p, "w", encoding="utf-8", newline="\n").write(t)
print("NOTES \u884c\u6570:", len(t.splitlines()))
