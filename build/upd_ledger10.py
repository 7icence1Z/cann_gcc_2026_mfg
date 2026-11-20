import io
p = "ops/radius/LEDGER.md"
t = io.open(p, encoding="utf-8").read()
if "## 04:37 v134" in t:
    print("ledger skip"); raise SystemExit
t = t.rstrip("\n") + """

---

## 04:37 v134（闭合窗 + 批内号剔除）造好并全绿 —— 顺带抓到一次会白扔一枪的门禁事故

`ops/radius/v134-closedlocal` = v125 的闭合窗 `[px[b], px[b+1])` + v115 的批内号剔除 `(j-xb)==(i-yb)`，
kernel 相对 v125 **只有 5 行**（第 133/141/149/157/168 行的剔除表达式），参考器新增 policy 23（`closedlocal`）。

**事故**：我最初给 v134/v125 带了 `RADIUS_BXMODE=1`，两者同时报 36/519 不一致，`git diff` 显示 kernel 只有那 5 行
\U0001f62c \u21d2 \u4e0d\u662f\u53d8\u4f53\u9519\uff0c\u662f**\u73af\u5883\u53d8\u91cf\u9519**\u3002v134/v125 \u7684\u5207\u6279\u5f00\u5173\u662f `seg = (td.ignoreSame != 0u)`\uff08\u4e0d\u770b bx\uff09\uff0c
\u800c `RADIUS_BXMODE=1` \u4f1a\u628a\u53c2\u8003\u5668 bx/by \u6539\u6210\u6309 ptr \u6570\u7ec4\u957f\u5ea6\u7b97 \u21d2 \u4e0e\u5185\u6838\u53d6\u503c\u4e0d\u4e00\u81f4\u3002
\u53bb\u6389 BXMODE \u540e\uff1av125 `519/519`\u3001v134 `519/519`\uff0cv134 `pre_submit` PASS\u3002

**\u6559\u8bad\u5199\u5165\u7eaa\u5f8b**\uff1a\u5f53\u53d8\u4f53\u5c42\u9762\u7684 diff \u4e0e\u5931\u8d25\u5c3a\u5ea6\u4e0d\u5339\u914d\u65f6\uff0c**\u5148\u6000\u7591\u95e8\u7981\u7684\u73af\u5883\u53d8\u91cf\uff08\u5c24\u5176\u662f\u591a\u4f59\u7684\u90a3\u4e2a\uff09**\uff0c
\u800c\u4e0d\u662f\u53bb\u6539\u53d8\u4f53\u3002\u9a8c\u8bc1\u624b\u6bb5\uff1a\u628a\u4e00\u4e2a\u5df2\u77e5\u5168\u7eff\u7684\u53d8\u4f53\u653e\u5728**\u540c\u4e00\u6761\u547d\u4ee4**\u91cc\u4e00\u8d77\u8dd1\uff0c\u5b83\u4e5f\u62a5\u9519\u5c31\u662f\u73af\u5883\u95ee\u9898\u3002

\u5f85\u53d1\u5e93\u5b58\uff0805:03 v125 \u5df2\u88c5\u586b\uff09\uff1av125\uff08\u95ed\u5408+\u5168\u5c40\uff09\u3001**v134\uff08\u95ed\u5408+\u6279\u5185\uff09**\u3001v135\uff08\u586b\u5145\u63a2\u9488\uff09\u3001v136\uff08\u5411\u91cf\u65e0\u95e8\u63a7\uff0c\u4f4e\u4ef7\u503c\uff09\u3002
"""
io.open(p, "w", encoding="utf-8", newline="\n").write(t)
print("\u53f0\u8d26\u884c\u6570:", len(io.open(p, encoding="utf-8").read().splitlines()))
