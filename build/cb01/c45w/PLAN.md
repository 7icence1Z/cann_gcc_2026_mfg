# c4/c5 成本账作战计划 (c45w)

开始时间 2026-11-26 12:00 (+08)
角色：c4/c5 两格研究员。硬约束：只新建、不上平台、不改既有文件。

## 第一步：核实基线
- [ ] ls ops/radius 找最大编号
- [ ] 找 v940-c2vec 基线包（现行基准）
- [ ] 读 op_kernel/radius.cpp：cells 臂 RadiusQueryCells / RadiusCellExact / RadiusCellRows / RadiusCellUB
- [ ] 确认行号：L1815-1818 路由、L1424-1440 UB 布局、L1555 整行快径、L1581-1599

## 第二步：成本账
- 四桶互斥：C(candidate build) / E(Exact 7 op) / O(Other 残差) / W(writeback)
- 每项带行号 + 单位(cycle/查询 或 cycle/块访问)
- 总账必须落在 584.988 µs (c4) / 266.638 µs (c5) 的 10% 内

## 第三步：m_c4 独立约束
- 候选：块访问次数 × n × 点块数 / ...；从 v438 的 c5 m≈5.1e3 推
- 若无独立路线 ==> 账对 m ∈ [1e4, 6e4] 分段

## 第四步：t/tbest 单价比式
- tbest_c4=85.356, tbest_c5=67.390
- 每(查询,候选点)对单价 us 比式

## 第五步：报告 + 预登记判据
