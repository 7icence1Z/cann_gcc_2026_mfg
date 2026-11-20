import io
P = "ops/radius/LEDGER.md"
s = io.open(P, encoding="utf-8").read()
block = """
## 2026-11-17 12:55 对账 E：用例 1 的 `ignore_same` 必为 1（由两次 Pass 反推，无噪声）

**已知（都有 sid）**：`v115`（门控局部剔除：仅 `ignSame` 为真才剔）用例 1 Pass prec=1；
`v169-fullscan`（**无条件**剔 `j==i`）用例 1 也 Pass prec=1。

**推理**：查询点与自身距离 `d2 = 0 <= r²` 恒成立，所以"是否剔除自身"在每个查询上都会改变输出。
两个包在这一点上相反，却都 Pass ⟹ 用例 1 上二者必然做同一件事
⟹ **用例 1 的 `ignore_same` = 1**（此时门控剔除与无条件剔除等价）。

**连带结论**：
1. 用例 1 是固定数据（多次提交 precision 恒为 1；同一缺陷在 v117b/v133/v153 上三次给出同一个 0.95562），
   所以它是**唯一无噪声的仪器**；用例 2 会重新出题。
2. **若用例 2 的 `ignore_same` 也是 1**，则所有"只在门控上有差别"的格在用例 2 上完全等价
   ⟹ `v115` 与 `v171-gattr` 的输出逐字节相同 ⟹ 0.5875 与 0.6375 的差纯粹是出题漂移。这条可用**零成本**验证：
   在本地用 IO 模式把 `ignSame` 强制为 1 跑 v115 与 v171，逐字节比对即可（不需要真机）。
3. 反之若用例 2 的 `ignore_same` = 0，则全部剔除类格退化为"不剔除"，而"全局号 vs 局部号"只有 `px != py` 时才有区别。
"""
s = s.rstrip() + "\n" + block
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("LEDGER.md: 已写入对账 E")
