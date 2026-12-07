# v2626-closed-unroll — 严格闭窗恢复四点展开

基线：v2625-batch-contract；父包 sid `6b15586385ad43bbe078449f`，公开c1 precision=0.9585416666666666。
本包状态：未提交平台。不得自动提交，等待用户review。

## 唯一变量
仅改变 `op_kernel/radius.cpp` 的 `RadiusScanQuery` 循环结构：
- 严格单段 `[xb,xe)` 不变；先计算 q0/q1/q2/q3，再按 j+0/1/2/3 依次比较、写入，满K `goto radius_done`。
- 剩余不足4点按标量尾段扫；无wrap；probe/bhead仍为无效参数。
- `r>0`、距离表达式、全局j==i剔除、尾槽(-1,-1)、RadiusPut守卫均不变。
- host、SetTiling、RunRange、Process与两个头文件逐字节保持v2625；完整kernel中函数外字节相同，生成器已断言。
- 明确diff：`build/v2626_checks/kernel.diff`。

## 预登记
- c1恢复precision_ratio=1.0：支持展开/代码生成机制解释v2625的c1退化。
- c1仍为0.95854档：展开不足以解释，下一步分离指针窗。
- 其它精度值逐值报告，不擅自归入上述两档；公开失败不写隐藏已修。
- 本包不提交平台；sid=未发。

## CPU验证
960随机网格运行（fp32/fp16×D2/D3×K1/3/8/17/64×Bx1/3×By1/4×r0/.75/2×ignore×bn1/40）PASS。
10专项×两bn=20运行PASS：D3、fp32、fp16、空批、缺批、r0、边界等号、global ignore、N9999、N10000。
总计980运行PASS。严格batch oracle，随机seed=2625。
只验证CPU核心；没有运行NPU或平台。明细：`build/v2626_checks/results.json`。

## 四文件
- `op_host/radius.cpp`: 7898 B，md5 `4a9ae0fa8e62ba3b0fb54e9d276ae3b4`，same_as_v2625=True
- `op_kernel/radius.cpp`: 29647 B，md5 `76976e91e192e2446ecd7fbab58becf0`，same_as_v2625=False
- `op_kernel/radius_tiling.h`: 1181 B，md5 `691356ffb330a6858152dbf15fc76356`，same_as_v2625=True
- `op_kernel/tiling_key_radius.h`: 322 B，md5 `617ecda0a215f355f7493123eb2fefc3`，same_as_v2625=True

workspace=0沿用；四文件总字节=39048；CRLF=0、BOM=无。

## 平台回执（lead review后提交；本节覆盖上面的未发状态）
- sid：`6b155ef485ad43bbe0907a3e`。
- 结果：公开c1仍为 `Wrong Answer`，precision_ratio精确 `0.9585416666666666`；c2–c8 `Skipped`。
- 四份提交源文件绑定一致，source_matches四项true。
- 原始回执：`build/v2626_checks/judge_raw.json`。
- 预登记裁决：恢复四点展开不足以解释c1；下一步分离单批指针窗来源。
