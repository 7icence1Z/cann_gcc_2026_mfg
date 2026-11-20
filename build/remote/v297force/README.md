# v297-row0localx —— 第 110 炮

* 语义基线：`v218-wrapscan`（`0.7125`）
* 唯一改动：`row0 = probe ? (i − xb) : i`（5 个写入点），`row1`/填充/剔除全部保持真实语义
* 假设：golden 的 `row0` 写的是**x 批内局部号** `i − ptr_x[b]`（`v256` 打的是 `i − ptr_y[b]`，是另一个表达式）
* 用例 1：门控关闭 + `bx==1 ⇒ xb==0` 代数恒等 ⇒ 构造性 Pass
* 门禁：`python -B tools/pre_submit.py ops/radius/v297-row0localx --semantics probe --base ops/radius/v218-wrapscan`
* 预登记与读法：见 [`NOTES.md`](NOTES.md) §5/§6
