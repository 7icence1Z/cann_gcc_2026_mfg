# v2627-single-full — 单批合法全窗归约

基线：v2625-batch-contract；lead review后已提交平台，结果已返回。唯一sid：`6b15604885ad43bbe0958ffa`。
唯一改动：RunRange窗口分支增加 `if (a.bx==1 && a.by==1) { xb=0; xe=a.n; xbe=xe; } else if (b<a.bx) { 原px窗 }`。
题面单batch ptr_x=[0,N]、ptr_y=[0,M]，该分支是合法同语义归约；诊断平台读取px端点路径差异。
不读、不外带ptr值；多批窗口、v2625标量逐j扫描、SetTiling、Process与其它全部代码不变。与v2626展开版组成2×2机制对照，未把展开引入本包。
host和两个头文件逐字节等于v2625；kernel替换前后逆变换逐字节一致，只有一个窗口hunk。

## 预登记
v2625基线c1=0.9585416666666666；v2626展开版实机也精确为0.9585416666666666（sid 6b155ef485ad43bbe0907a3e）。若v2627的c1恢复1.0，单批窗来源差异足以解释c1；若仍为0.95854档，则该窗归约不足以解释c1。
其它精度值不归入上述两档。CPU测试不裁决平台机制；生成检查脚本不提交平台。

## 验证
960随机网格 + 10专项分别bn=1/40共20次，总980次严格batch oracle逐元素PASS。
随机seed=2625，与v2625覆盖相同；上述980运行只验证CPU核心，平台结果另列于下节。
明细 `build/v2627_checks/results.json`；唯一diff `build/v2627_checks/kernel.diff`。

## 四文件MD5
- `op_host/radius.cpp`: 7898 B，MD5 `4a9ae0fa8e62ba3b0fb54e9d276ae3b4`，same_as_v2625=True
- `op_kernel/radius.cpp`: 28205 B，MD5 `c22b7a457fee5438c28d207797db26f6`，same_as_v2625=False
- `op_kernel/radius_tiling.h`: 1181 B，MD5 `691356ffb330a6858152dbf15fc76356`，same_as_v2625=True
- `op_kernel/tiling_key_radius.h`: 322 B，MD5 `617ecda0a215f355f7493123eb2fefc3`，same_as_v2625=True

四文件总字节=37606；workspace=0沿用，CRLF=0、BOM=无。

## 平台结果（lead回传）
- 唯一sid：`6b15604885ad43bbe0958ffa`；提交级结果 `Wrong Answer`。
- c1：`Pass`，precision_ratio=`1.0`。
- c2：`Wrong Answer`，precision_ratio=`0.18125000000000002`。
- c3–c8：`Skipped`；隐藏点字段为null，不据此报告隐藏通过或失败。
- 四份提交源码匹配：source_matches四项true。
- 原始回执：`build/v2627_checks/judge_raw.json`。
- 预登记裁决：v2625与v2626的c1均精确为0.9585416666666666，本包仅改变单批窗来源后c1恢复1.0；单批窗来源差异足以解释c1。此结果不证明ptr_x数据损坏。
- 本包c2失败，不晋升；暂停新包构建，等待lead决定后续最少提交方案。
