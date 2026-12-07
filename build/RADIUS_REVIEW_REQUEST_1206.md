# Radius 3160：公开 TC2 与批窗实现的核对材料

## 发给出题/评测维护方的正文（草稿，未发送）

问题：点云计算 Radius，problem ID `6af1ca066bd0f9be379a6c84`，制造专场。
官方当前详情：<https://cannjudge.cn/api/problems/6af1ca066bd0f9be379a6c84>。
2026-12-06 本轮匿名 GET 核对：`version_no=1`、`judge_revision=0`、`total_testcase_count=15`，题面仍要求同 batch 内扫描、first-K、两面定长int64、空槽(-1,-1)，单batch ptr_x=[0,N]。

请求核对下列三份已经绑定全部四源码的提交：

| 包 | sid | 实际改动 | 平台结果 |
|---|---|---|---|
| v2625-batch-contract | `6b15586385ad43bbe078449f` | 所有查询按ptr_x批窗扫描，标量循环；删除全数组取头/跨批补尾 | TC1 WA，precision=0.9585416666666666；TC2–8 Skipped |
| v2626-closed-unroll | `6b155ef485ad43bbe0907a3e` | 相对v2625只恢复同一批窗内四点展开 | TC1仍WA，precision完全相同 |
| v2627-single-full | `6b15604885ad43bbe0958ffa` | 相对v2625只在Bx=By=1时将扫描窗归约为[0,N)，多批仍为[ptr_x[b],ptr_x[b+1]) | TC1 Pass/1；TC2 WA，precision=0.18125000000000002；TC3–8 Skipped |

三份回执的host_cpp/kernel_cpp/tiling_h/tiling_key_h均与本地实际提交源码逐字节匹配。全部未申请workspace，输出int64每查询K槽，尾部两面均-1。

请核查并返回以下最小诊断，不要求公开隐藏点：

1. 对TC1，确认逻辑N、storage dim0、Bx/By与ptr_x端点是否满足单批[0,N]关系；说明[ptr_x[0],ptr_x[1])与[0,N)在本例是否应严格等价。
2. 对v2627的TC2，给出第一个错误槽的查询i、对应批b、参考j、实际j，并判断参考j是否在[ptr_x[b],ptr_x[b+1])。先返回是否在窗内与错误类别也可，无需整份数据。
3. 确认15点使用的radius.py与当前公开题面是同一套成员/顺序规则；若参考有题面未写的分支，请给通用语义，不给shape签名例外。

我们没有将完整CPU门禁当设备通过。为排除输出入口遗漏，已经直接编译原KernelRadius::Init/SetTiling/Process，在CPU运行39936组核数/地址相位组合：候选两面逐元素全等、前后保护区正常、槽覆盖与64B缓存行核归属无冲突。这不替代目标编译器与真实输入诊断。

本次请求的目的：拿到一条可操作的错误类别或首错槽，停止用整单WA盲猜多个隐藏语义轴。

## 本地附件索引

- [候选说明](../ops/radius/v2627-single-full/NOTES.md)
- [v2625原始回执](v2625_checks/judge_raw.json)
- [v2626原始回执](v2626_checks/judge_raw.json)
- [v2627原始回执](v2627_checks/judge_raw.json)
- [v2627唯一改动diff](v2627_checks/kernel.diff)
- [实际入口门禁报告](v2627_entry_checks/REPORT.md)
- [实际入口门禁汇总](v2627_entry_checks/results.json)

## 本轮无额外提交的排除项

- 按真实Process公式穷举m1..80、K1..65、bn=min(40,m)、基址低位0/8/.../56共41600配置，111196800槽写入，无漏写/重复/跨核同行写。
- 官方Scalar GM文档确认64B DCache；官方单算子/SuperKernel适配文档确认普通单算子编译尾部自动DCCI，因此不为本轮添加猜测性输入Invalidate或尾flush。
- r0、global j==i、有限fp16距离平方的溢出/下溢未发现当前源码缺陷，不再发这些轴的同义包。
- v2628只修空批，本地已证有改正效果，但与既有空批修复记录重叠，本轮保留不提交。

本材料仅保存到本地，未向任何联系人发邮件、未发布issue、未上传附件。
