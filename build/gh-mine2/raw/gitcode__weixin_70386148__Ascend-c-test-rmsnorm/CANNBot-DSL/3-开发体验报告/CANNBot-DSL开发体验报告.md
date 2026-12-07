# CANNBot-DSL RMSNorm 算子开发体验报告

> 交付件 3 / 3：算子开发体验报告
> 算子：RMSNorm（带 rstd 输出）｜语言：CANNBot-DSL 0.0.3（wheel）
> 设备：Ascend950PR_9589 ×2｜CANN 9.2.0｜conda sunyy_cannbot（py3.12.14）
> 开发日期：2026-09-14 ~ 09-15（单日主体完成：环境解阻 → 实现 → 精度 16/16 → 性能调优 95.33% 达标）
> 同期参照：Triton-Ascend（8.76 分）、Ascend C Basic API（7.90 分）

---

## 0. 总评与六维评分

| 维度 | 得分 | 一句话 |
|---|---|---|
| 环境准备 | **7.0** | wheel 一直在镜像上却因 cp312 可见性被误判"不存在"一周；找到入口后 10 分钟建成 |
| 资料样例 | **8.0** | 官方样例即 950 性能范式教科书；skills 陷阱表价值极高；但核心 API 无文档页 |
| 算子设计与实现 | **8.5** | Python 写寄存器代码，@kernel/@jit 模型干净，30–60s 迭代周期，设计自由度充分 |
| 精度调试 | **6.0** | 两个"能静默跑错"的深坑（tile_view 语义 ×2），零静态防线，device 错误无回栈 |
| 算子调优 | **6.5** | 能力够用最终达标，但每步归因要靠 msprof 窗口（共享机实测单点 10–90 分钟） |
| 泛化性 | **9.0** | 16 shape 零配置免调优全过，JIT 特化 + 双分支自动路由，单实现覆盖三 dtype |

**综合：7.5 / 10**

**一句话总评**：CANNBot-DSL 用"Python 前端 + raw_reg 950 范式"把 Ascend C 的寄存器算子开发拉到了脚本语言的迭代速度——一旦趟平 tile_view 语义暗坑并锁定正确的批处理结构，从 86% 到 95% 达标的每一刀都切得动；但闭源 wheel + 无 API 文档 + 共享 profiling 会话互斥让"排障"和"测一点"的成本远高于写代码本身。

---

## 1. 环境：wheel 曾是"幽灵堵门"，找到门后一路绿灯（7.0 分）

**前情**：项目启动时 CANNBot-DSL 被判定为 7 语言中唯一阻塞项——SOP 记录"cannbotdsl 0.0.3 不在 pip 镜像上，只能本地 wheel 安装"，本机无预置，多轮排查（pip 两源/conda/npm/gitcode releases+forks/install-helper/全盘 find）均无果。

**真相**：包**一直在华为云 pypi 镜像上**（cannbot-dsl 0.0.3/0.0.2，仅 cp312 wheel）。所有检查用 py3.14 默认解释器执行 `pip index versions`——pip 对 ABI 不匹配的包直接返回 "No matching distribution"，与"包不存在"完全同形。用户一句"好像需要 py312"点破。

**环境搭建实际耗时**：py3.12 conda 环境 + `pip install cannbot-dsl==0.0.3` + torch/torch-npu/numpy 常规依赖，**约 10 分钟一次成功**。`install_deps.sh` 官方校验全绿，官方 rms_norm 样例真机用例直接 PASSED（L0–L3 四级全通）。

**扣分点**：① cp312-only 无任何提示（pip 报错不区分"ABI 不符"与"不存在"）；② 仓库 install_deps.sh/requirements.txt 的"本地 wheel 预置"注释是 CI 场景约定，误导分发光景判断；③ Roadmap 承诺 2026/08 公开分发，9 月中仍未在 README 提及镜像可用——**分发已就位，文档没跟上**。误判一周的机会成本由这条链共同造成。

## 2. 资料：官方样例即"性能范式教科书"，但需要自备译码能力（8.0 分）

- **官方样例仓**（samples/rms_norm，518 行）直接给出 950 impl 的 DSL 等价物：raw_reg 范式（`vload_unpack B16_TO_B32` / 垂直累加 / `vreduce_sum` / `vdup_lane0` / `vstore_pack`）、双分支（行全载/列切分）、尾块 mask 处理、牛顿迭代 rsqrt。对照 AscendC 开发时"文档不写、样例不教，只能读内部 impl 头文件"的困境，DSL 的样例直接是答案。
- **cannbot-skills 的 25 条陷阱表**价值极高——本次实际命中 #4（动态区域禁 early-exit），另撞出 2 个未入表的坑（见 §4）。
- **缺失**：API 参考文档刚起步（PR #52 未合入）；`tile_view`/`Channel`/`Buffer`/`mem_copy` 等核心抽象无文档页，语义只能从样例反推；wheel 闭源，报错栈到 `cannbotdsl/core/*.py` 为止，CANNIR verifier/lowering 内部不可见（gitcode issue #6 用户同此抱怨）。

## 3. 开发：Python 写寄存器代码，抽象层级选得好（8.5 分）

**编程模型**：`@kernel` 类（`__init__` 静态规划 UB 预算与 Channel/Buffer 布局，`__call__` 行派发，`@jit` 方法承载 kernel 主体）+ host 层任意 shape/dtype 自动 JIT 特化。改代码到出结果**约 30–60 秒**（含 JIT 编译），全程无编译系统/IDE 负担——比 AscendC 的"cmake + 二进制 demo"循环轻一个数量级。

**设计自由度**：自研版与参考样例三处刻意不同（更简的归约结构/一步牛顿/分块广播），全部按预期工作；一步牛顿的 rstd 误差 1e-10~1e-7 对 1e-4 容差余量充足。raw_reg API 面就是 950 寄存器指令的 Python 化，向量建模、mask 语义、内存层级（GM/UB/L1）显式可控，无 AscendC 高阶 API "ReduceSum 无 bf16" 之类的型号限制。

**表达力天花板**：跨行交错、行对批处理、双通道 rstd——需要的结构都能表达，代价是显式重复（无跨 @jit 辅助函数的寄存器值传递，行对代码靠复制偏移基址实现）。

## 4. 精度关：两个"静默跑错"的深坑（6.0 分）

**坑 1：`tile_view` 坐标语义（两次学费，本报告最核心发现）**——`tile_view(gm, shape, (i, j))` 第三参是 **tile 网格坐标**（第 (i,j) 个 shape 大小的块），不是元素坐标：
- 第一次（ColSplit）：`(row, t*ct)` 元素坐标理解 → t≥1 时列偏移 = t·ct·ct → GM 越界。fp32 微实验**硬错误 507035**，bf16 用例**读到垃圾 → NaN → rstd=F32_MAX**——同一 bug 两种爆法
- 第二次（行对批）：`(2,n)` tile 的行坐标是"**2 行 tile 网格坐标**"——`(rs,0)` 是第 rs 个行对（元素行 [2rs, 2rs+2)）而非 [rs, rs+2)。按元素坐标传参导致小 M 静默错值、大 M 越界崩
- 两次的共同危险模式：**在 tile 形状行维=1 或坐标=0 的场景，两种语义解释等价，错误代码"能跑对"**——直到多 tile/非零基址才爆
- 定位成本：各约 20–30 分钟（受控微实验 + 样例逐行比对）；报错在 device 侧无回栈，Python 侧无警告。若没有参考样例对照，预计以小时计

**坑 2：`math.ceil` 不被前端常量折叠**——`if folds == 1:`（folds 来自 math.ceil）被当动态 if，跨 region 数据流直接报错；纯 int 算术条件（`ns % 2 == 1`）能折叠。报错信息（"Initialize 'total' before the region"）指向正确行但根因（折叠失败）不显式。

**其余零调参**：一步牛顿、mask 补零、溢出/零保护一次写对；S1–S10 免调优 10/10；首版即 14/16（含全部非对齐/3D/极端用例）。

**正面体验**：冻结用例表的奇偶/对齐覆盖设计非常有效——v5 重构引入的奇数 ns 尾段索引 bug 被第一轮回归精准拦截（症状与奇偶性完全相关，30 秒定位）。

## 5. 性能关：五版迭代从 86.49% 到 95.33%（6.5 分）

| 版本 | 改动 | 成绩 | 归因手段 |
|---|---|---|---|
| v1 | 基线 | 86.49% | PipeUtilization：vec 0.727 vs builtin 0.613 |
| v2 | 成对折叠减归约指令 | 83.71% | vec -16% 但时间不变 → **假设证伪**（最有价值的一轮） |
| v3 | 寄存器累加去屏障 | 74.00% | 长依赖链回归 → 回退（负结果也是归因） |
| v4 | R=2 行对批处理 | 86.62% | 每行结构性开销（MTE2 粒度/vf region/通道同步）是主要矛盾 |
| v5 | 行对内两行交错 | **95.33%（reps5）** | mask 共享 + gamma 单载入 + 单屏障/对 |

最终成绩：**V5 = BuiltIn 的 95.33%（5 组配对中位数）**，达标线 95% PASS；管道占比与 builtin 对齐（vec 0.587 vs 0.592、mte2 0.896 vs 0.927）。V4 decode 对照 77.84%（M=1 单 block + 列切分两遍扫描 vs builtin 单遍驻留，策略差异如实记录）。

**调优体验的最大摩擦不是语言，是测量**：
- msprof 会话全局互斥，共享机上其他用户任务使单次数据点实际耗时 10–90 分钟；守卫轮询 + 重试成为必需品
- 快速迭代手段全部失效：torch event 被并发任务污染（125ms 级、3 倍方差）、torch+cpu 无 kineto NPU 插件、torch_npu.profiler 是目录导出型且同样占会话
- 跨窗口 builtin 中位数波动 ±15%（51.65–59.83us）——PERF_REPS=5 配对中位数确实是唯一可信口径（验证了冻结协议的必要性）
- 换一个角度：如果能像独占机器那样 1 分钟一个数据点，这五版迭代当天上午就能收敛——**DSL 本身的调优表达力是够的**

## 6. 泛化性：JIT 特化 + 双分支自动路由（9.0 分）

- host 层任意维输入展平 + (shape, dtype) JIT 特化，16 个评测 shape 全部零配置直跑（含 4D/质数宽/双非对齐/N=1）
- FullLoad/ColSplit 路径由 UB 预算公式自动判定（含 depth 2/1 降级、R=2/1 行对预算），比 AscendC 版按 shape 手推参数自动化程度更高
- 三 dtype 单实现覆盖（`const_expr(is16)` 分支），无 C++ 模板三份实例化
- 局限：ColSplit 的 col_tile 取最大 ≤8192 因子，大质数 N 退化 tile=1（评测未覆盖，已记录）；每 shape 首次 JIT ~30s，动态 shape 场景需编译缓存策略

## 7. 综合思考与建议

**给 DSL 团队的建议**（按优先级）：
1. **`tile_view` 坐标语义入文档 + 静态越界检查**——两次学费证明了这是"能静默跑错"的最危险类别；shape 已知时 `t·ct·ct > num_col` 完全可编译期检出
2. **trace 期常量折叠的失败要显式**——`math.ceil` 等调用导致 if 被当动态 region，报错与根因脱节；建议 folding 失败时告警或文档列出可折叠表达式白名单
3. 文档站补齐 Channel/Buffer/tile_view/mem_copy 语义页与类型签名；25 条陷阱表从 skills 提炼进官方文档
4. 分发状态同步（wheel 已在镜像、README 仍写"近期发布"）+ cp312-only 显式标注
5. device 侧错误（507035 等）回传 kernel 名/坐标线索，降低"无回栈"定位成本
6. 考虑轻量 kernel 计时原语（不占 profiling 会话的 event 计时），改善共享环境下的调优体验

**与 AscendC/Triton 的体验对比**：
- **vs Ascend C Basic（7.90）**：DSL 用样例+陷阱表把"读内部 impl 头文件"的隐性知识显性化了，迭代快一个数量级；但 AscendC 的编译期检查（类型/模板）拦截了更多低级错误，DSL 的两个 tile_view 坑在 C++ 里大概率编译期就炸。调优终态相当（95.33% vs 101.02%，DSL 略低但 V5 均达标）
- **vs Triton-Ascend（8.76）**：Triton 的自动 tiling 和更成熟的工具链仍占优；DSL 的优势是 raw_reg 对 950 底层的直达性（Triton 隔着一层编译器黑盒）和样例范式完备度
- **定位**：DSL 处于"下层表达力像 AscendC、上层迭代速度像 Triton"的中间态——这个定位对算子工程师是真实价值，值得补齐文档与防线后推广

---

## 附：开发时间线（DEVLOG 摘要）

| 阶段 | 耗时 | 内容 |
|---|---|---|
| 环境解阻（跨会话） | ~1.5h | 渠道排查 → py3.12 破局 → 10min 建成 |
| 规划勘察 | ~40min | 样例/skills/协议三线并读，API 能力核查 |
| 实现 v1 + 冒烟 + 首轮精度 | ~35min | 1 类编译错误；14/16，ColSplit 双例失败 |
| tile_view 坑定位修复 + 复测 | ~40min | 16/16 PASS |
| 性能 v1 基线 + 诊断 | ~1h | 86.49%，vec 过载假设 |
| v2/v3 假设证伪轮 | ~2h | 83.71%/74.00%（含回归定位） |
| v4 行对批 + tile_view 第二课 | ~1.5h | 86.62%，冒烟盲区教训 |
| v5 交错 + 单组验证 | ~1h | 58.63us（慢 builtin 窗口 102%） |
| 最终 reps5 采集 | ~2.5h | **95.33% PASS**（含共享机等待） |
| 报告交付 | ~1h | 三件套 + DEVLOG 收尾 |
