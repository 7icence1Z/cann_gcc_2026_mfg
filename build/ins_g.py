import io
p = "ops/radius/LEDGER.md"
t = io.open(p, encoding="utf-8").read()
anchor = "## 已提交记录（按时间）"
add = """### G. 「向量路径判死」这句要降级（2026-11-17 10:30，v117b 复核）

- `docs/research/v117b_review.md`（7 项检查 3 项 FAIL）指出 v117b 的 213 个错元素有两个**从未修过的**具体缺陷：
  `gg`（`:234`）**从未初始化** ⇒ `:346` 读未初始化 UB；`:332` 复现判据写的是 `d2 < r2`，而契约要求 `d2 <= r2`。
- 而 v133 修的是 **WAR 同步**，精度一位不变（0.955625 与 v117b 逐位相同）⇒ **修错了地方**。
- 因此本节下面「向量路径判死（`:775`）」应读作「**v133 那次修复未命中根因**」：
  27.86 µs 的 1.53× 收益仍然是**未被证伪**的，重开条件是把 `gg` 初始化 + `<=` 改对后再打一炮。
  ⚠️ 但这是**速度**议题，优先级低于用例 2 的语义；在 case 2 = 1.0 之前不要动向量路径。

"""
assert t.count(anchor) == 1
io.open(p, "w", encoding="utf-8", newline="\n").write(t.replace(anchor, add + anchor))
print("inserted, lines:", len(io.open(p, encoding="utf-8").read().splitlines()))
