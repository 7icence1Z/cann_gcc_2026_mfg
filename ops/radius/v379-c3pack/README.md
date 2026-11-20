# v379-c3pack

> **v379-c3pack（未发炮；批打包的第一格，只做 D=2 = c3/c4/c6）**：血统 = 第 161 炮 `v373-ntab`。
> **唯一变量** = `RadiusGridScan` 的**逐对**稠密链换成「**Q 对拼进一条 2048 lane 的链**」
> （每对先用一维 x0 预筛把候选挤进 128 lane 固定槽，攒满 Q 槽后一次跑链、再按段写回）。
> **这不是"缩短"，是"变宽"**：这条链是 `R = 1`、延迟受限（L4），缩 lane 数一分不省，多带 lane 白送。
> 按 `T(Q) = Np·(A + B/Q)`、`A ≈ 143`、`B ≈ 160`、`Q = 16` ⇒ **224/153 = 1.46×**（区间 1.37–1.46×，
> 假设 L4 成立；`Q` 只能到 8 时 1.30–1.37×）。**c1/c2/c5/c7/c8 一格不解决。**
> 门禁：`_suite_vec` **29/29 PASS**（含新增的 `packmix` / `packofl` 两个溢出门用例）、
> `_syn_new` fail **0/13**、变异非空证明 **FAIL 2/29**。
> 内核 **106243 B / 1702 行 / `crlf=0`**，比基点 **+8187 B**（≤ 上限 +8192）；md5 `BFB60909…CD1D82A7`。
> 设计、两个真 bug（`ixs` 点号表越界 / pad lane 假命中）、体积账、以及**为什么这套证明算数**全部在
> [`NOTES.md`](NOTES.md)。设计层文档（`T(Q)` 推导、Q 表、逐格上限）见
> [`build/research/speed2/pack.md`](../../../build/research/speed2/pack.md)。

# 算子编译

安装 CANN Toolkit 9.0 或兼容版本及 CMake，然后执行：

```bash
source /path/to/cann/set_env.sh
cmake -S . -B build -DCANNJUDGE_COMPILE_JOBS=4
cmake --build build --parallel 4 --target binary package
```

编辑 op_host 和 op_kernel 下的源码。安装包生成在 build 目录中。
工程使用生成时指定的芯片型号；本工程提供编译流程。
