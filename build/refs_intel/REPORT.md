# `refs/搜索大佬日志清单.md` 逐条解读（refsintel，2026-11-18 00:1x 北京时间）

> 输入：`refs/搜索大佬日志清单.md`（**全文读毕**，8334 B / 63 个换行 / 64 行含尾行）
> 任务：① 四类盘点 ② 针对 04 Radius 的三问三答 ③ 与已有情报去重
> 纪律：未联网、未改 `ops/`、未改 `refs/` 任何文件、未 commit。引文全部给行号；推断处标「推断」。

---

## 0. 文件体检（先读这节，否则会被它的排版骗）

### 0.1 物理事实（实测）

| 读数 | 值 | 命令 |
|---|---|---|
| 字节 | 8334 | `[IO.File]::ReadAllBytes` |
| 字符 | 5978 | 同上 UTF-8 |
| `\n` | 63 | 正则计数 |
| `\r\n` | **0**（纯 LF，未被 CRLF 污染） | 同上 |
| 行数 | 64（含末尾空行） | `-split "\n"` |
| 结束符 | 以换行结尾 | — |

标注的「64 行、8334 B」**与实测完全一致** ⇒ 文件没被截断过（是原样入库的）。

### 0.2 结构缺陷 4 处（都在文件尾部，读表时必须绕开）

| 行号 | 缺陷 | 后果 |
|---|---|---|
| L27 | `\| 13c \| `.**``** —— 行在反引号处**断掉**，后半截丢失 | 13c 是**空条目**，标题+地址+说明全无，无法归类，也说明原表至少有 1 行内容真的丢了 |
| L28 | 以 `_官方算子代码\cann-ops-competitions-gitcode\`` 开头，是**上一行的续行**（本地地址 / 网页地址 / 说明三列仍成立） | 表头只剩 3 列却能读；它就是 13d（cann-ops-competitions） |
| L29 | `an2inf_今日澄_汇报\`` 开头 + 4 列内容 —— 是**孤儿行**（前半行 `<序号> \| `.<` 被吃掉） | 这一行只能按"今日澄 / nan2inf AscendC-op 汇报"读，**没有可用条目号**；我下文用「L29」指它 |
| L62–L63 | 编号**回到 21、22**，与 L49(#21 AscendCraft)、L52(#22 SyFI) **撞号** | 任何"按编号引用"都会歧义 ⇒ 本文一律 **行号 + 编号双写** |

⇒ **实操结论**：这张表只能按"行号"引用，不能按编号引用。原作者应该是把三批不同时间的调研结果（A 类、论文类、11-06 增量）**直接拼接**在一个文件里，才出现编号回绕与残行。

### 0.3 「本地」到底指哪台机器（本轮核实）

| 检查 | 结果 |
|---|---|
| `C:\Users\21670\Desktop\电力\.cannbot\竞赛情报\` | **不存在**（`Test-Path` = False） |
| `refs\gitee\` / `refs\NPUKernelBench\` / `refs\Ascend-Kernels-S8\` | **均不存在** |
| `refs/` 实际 9 项 | `ascend-c-audit, ascendc-example-celu, ascendc-ub, cannjudge-platform, eigh-project, others, radius-research, 算子库_JSONL数据集` + 本清单 |

⇒ 清单 L8 声明的本地根目录是**另一台机器**。**13 条"已下载"在本仓一条都没有**，对今天的我们，它们的可得性等价于"只有 URL"——除一个例外（见 §4，`refs/算子库_JSONL数据集` 已覆盖其中一条的内容树）。

---

## ① 分类盘点（4 张表）

表内「本地在本仓？」一栏：**无** = 本仓 `refs/` 无此物且 `Test-Path` 为假 ⇒ 今天等于"只有 URL"。

### A 类：官方赛季仓（7 条）

| 编号 | 行号 | 仓 | 内容（照抄清单说明的要点） | 本地在本仓？ |
|---|---|---|---|---|
| 2 | L13 | gitee `ascend-operator/s3-team-lstm` | 官方组织 S3 赛季仓，完整克隆含历史 | 无 |
| 3 | L14 | gitee `ascend-operator/s4` | 官方组织 S4 赛季仓 | 无 |
| 4 | L15 | gitee `ascend-operator/s6` | 官方 S6（**GroupNorm**，op_host/op_kernel） | 无 |
| 5 | L16 | gitee `ascend-operator/s7` | 官方 S7（**L1Loss/Softplus**）；**4 commits，commit message 带官测耗时** | 无 |
| 13a | L25 | gitee `ascend-operator/s8` | 官方 S8 样例赛道：**Add/Greater/Softmax/Utils**（含公共库 `utils_kl.h`）；浅克隆 | 无 |
| 13d | L28 | `.\3_官方算子代码\cann-ops-competitions-gitcode\` | gitcode `cann/cann-ops-competitions`：**S9 submissions 12 队×5 算子 + champ2 14 队×4 + S8 9 队×5 + 天梯/高校赛区全量**；点名 `宇宙不怎么闪烁`（SquareSumV1 009 版本台账嵌 README）与 `uuku` | **部分有**（见 §4：本仓 JSONL 已含其 `04_tasks` 子树） |
| 21(撞号) | L62 | `.\3_官方算子代码\cann-ops-competitions\`（11-06 增量） | GHM 赛区全套、华北初赛补齐、5 新赛区 final、天梯 Aug/Sep | 无 |

> ⚠️ A 类里 **没有任何一条的说明提到点云 / 半径 / 近邻**。明确的算子面是 LSTM / GroupNorm / L1Loss / Softplus / Add / Greater / Softmax / Utils ——与 04 Radius **无交集**。

### B 类：获奖队仓 / 对手提交（7 条）

| 编号 | 行号 | 仓 | 内容 | 本地在本仓？ |
|---|---|---|---|---|
| 6 | L17 | gitee `Doubleen233/ascend-c-s5-base` | 获奖队"经常帮助跷家人" S5 仓 | 无 |
| 7 | L18 | gitee `Doubleen233/ascend-c-s6-base` | 同队 S6 | 无 |
| 8 | L19 | gitee `Doubleen233/AscendC-S7-Base` | 同队 S7（**Softplus/Trace**，含 `custom_opp_ubuntu_aarch64.run` 部署包） | 无 |
| 9 | L20 | gitee `Doubleen233/ascend-c_25_26_final_base` | 同队 25-26 **决赛**仓 | 无 |
| 1 | L12 | github `heiheiha798/Ascend-Kernels-S8` | **S8 Assign 单项第 3**；源码 + 测试 harness + **`docs/official_attempts` 逐次官测记录** + `docs/ascend_c_kernel_skill.md` + `docs/local_case_workflow.md` + `docs/s8_challenge_spec.md` | 无 |
| L29(残行) | L29 | github `nan2inf/AscendC-op`（`汇报/`） | 多赛季连续迭代者"今日澄"7 文档：**S7 PdistGrad** + S8 Scale + 冠军赛 Erfinv；含 **hidden case4 真实 shape `[23,114352,269]`**、倒序 `Duplicate` 对齐技巧、**v6→v20 负向实验全表**、1024B block tiling 模板 | 无 |
| 22(撞号) | L63 | `.\电力赛对手提交\`（11-06 新增） | `gitcode.com/cann/elec-ops-inspection` **PR#56**：电力赛唯一已合并对手提交（dihidao `safetybelt` 337 行 kernel，**GatherMask 方案**）；其余 PR 全 open | 无（但 `code_elec.jsonl` 有同仓其它队，见 §4） |
| 13b | L26 | 无仓（名单元数据） | S8 五算子完整奖牌表；**核心提醒：开源仓 ≠ 获奖版**（三/七七饱/小苹果 0 目录） | 不适用 |

> B 类价值判断：**性能/工程手法**密度最高（部署包、tiling 模板、通道对齐、负向实验表），但 **算子面全是 Assign / Softplus / Trace / Scale / Erfinv / PdistGrad / Fills 一类**，**只有 PdistGrad 与"距离"沾边**（见 §2.1）。

### C 类：工具与框架（4 条 + 1 个配套仓）

| 编号 | 行号 | 物 | 内容 | 本地在本仓？ |
|---|---|---|---|---|
| 10 | L21 | github `KuaaMU/agent-plugins` | `skills/long-horizon-skills/SKILL.md`（**六大失败类**）+ `references/profiles/ascend-cann.md`（Ascend/CANN 攻坚 profile） | 无 |
| 11 | L22 | github `KuaaMU/ascend-operator-tackling` | "**Goal-driven, evidence-first** Ascend/CANN operator development and tuning skill" | 无 |
| 12 | L23 | github `weich97/NPUKernelBench` | AscendC **算子生成评测框架**：`tasks/level1-3`（**每题带 answer/0/op_kernel 参考实现**）+ `framework/` + `kernel_generator/` + docs；2402 文件 27 MB，**无 .git 历史** | 无 |
| 28 | L56 | github `flagos-ai/awesome-LLM-driven-kernel-generation` | 综述（IJCAI 2026）的配套仓库 | 无 |
| 22'SyFI | L50 | `mlsys26.flashinfer.ai` | SyFI 复盘文里给的竞赛官网 | 无 |

> C 类与我们的关系：**#10/#11 是"课题化"的 skill 包（与 `refs/ascend-c-audit/SKILL.md` 同形态）**；**#12 是唯一"带参考实现"的算子集**；两者结合是"程序化拿参考实现"的唯一入口。

### D 类：复盘文章 / 论文 / 视频（20 条）

| 编号 | 行号 | 源 | 一句话内容 | 本地在本仓？ |
|---|---|---|---|---|
| 13 | L24 | 知乎 `p/701340321` | **S1 金奖复盘全文转录**（0xCCCCCCCC：Addcmul/ClipByValue/Spence/Cross/InstanceNorm 五算子优化） | 无（本地只有 md 名，本仓无该 md） |
| 14 | L37 | hiascend 博客 | 《打比赛摸出来的算子开发经验》（JS 渲染，只抓到标题+要点） | 无 |
| 15 | L38 | 知乎 `p/715250579` | 昇腾官方《算子性能优化实用技巧》流水优化篇（内存/Tiling 同系列） | 无 |
| 16 | L39 | B 站 `BV1Bf421D7RC` | CANN 训练营挑战赛四大获奖团队分享（**视频**） | 无 |
| 17 | L40 | 华为开发者论坛 | 《使用 CANNBot-skills 开发 Ascend C 算子样例经验》 | 无 |
| 18 | L41 | hiascend | 【课程第一课】Ascend C Skills 全景入门实战 | 无 |
| 19 | L42 | hiascend 论坛 | S6 优秀队伍代码开源帖（JS 渲染抓不到正文；其线索对应的 Gitee 仓已=A 类 #3–#5） | 无 |
| 20 | L48 | arXiv `2601.07160` | AscendKernelGen（ACL 2026 Findings），其开源基准 = #12 | 无 |
| 21 | L49 | arXiv `2601.22760` | AscendCraft：DSL 引导转译 | 无 |
| 22 | L50 | arXiv/SyFI 博客 | MLSys 2026 FlashInfer 大赛冠军复盘 | 无 |
| 23 | L51 | arXiv `2607.16831v1` | MSInfer（同赛事 Agent 赛道） | 无 |
| 24 | L52 | arXiv `2507.11948` | Kevin：多轮 RL 写 CUDA kernel（ICLR 2026） | 无 |
| 25 | L53 | arXiv `2601.00227v1` | FlashInfer-Bench（**评测防 reward hacking**） | 无 |
| 26 | L54 | makora.com | **自动 kernel 优化里的 reward hacking 手法归纳** | 无 |
| 27 | L55 | arXiv `2508.20258` | SwizzlePerf：profiler 计数 + 硬件规格注入 prompt | 无 |
| 28 | L56 | arXiv `2601.15727` | 综述：LLM 时代的自动 kernel 生成 | 无 |
| 29 | L57 | alphaxiv `2603.23566v1` | 用于**昇腾 NPU 算子优化的情景式智能体** | 无 |
| 30 | L58 | arXiv `2505.02146` | QiMeng-Xpiler（OSDI 2025）：LLM 转译国产 NPU 算子 | 无 |
| 31 | L59 | ACM `10.1145/3820380` | NPUMeter：昇腾解析性能模型 | 无 |
| 32 | L60 | arXiv `2502.10517` | KernelBench（ICML 2025）开山之作 + 代码仓 | 无 |

> D 类里对我们**唯一"能改判题读数解释"的**是 #25/#26（reward hacking 与评测防作弊口径），其余是**性能与选题方法论**，与"用例 2 precision 卡在 0.70"无直接关系。

### 分类计数

| 类 | 条数 | 本仓已下载 | 关键判读 |
|---|---|---|---|
| A 官方赛季仓 | 7 | 0（13d 内容树部分有） | 算子面与 04 无交集 |
| B 获奖队/对手 | 8 | 0 | 手法密度最高；PdistGrad 是唯一"距离类" |
| C 工具与框架 | 5 | 0 | #12 是唯一"带参考实现"的入口 |
| D 复盘/论文/视频 | 20 | 0 | 性能与选题方法论为主 |
| 残缺/元数据 | 2（L27 13c、L26 13b） | — | 13c 不可用 |

---

## ② 针对 04 Radius 的可执行建议

### 2.1 哪几条「可能含半径近邻 / ball query / KNN / 点云，或它的 golden 参考」？

**先摆一条硬事实（grep 实证）**：清单全文对 `radius|Radius|点云|近邻|KNN|knn|ball|PointCloud|Distance` 的匹配数是 **0**（`grep` 用具名工具扫全文，无命中）⇒ **清单本身没有一条自认与 04 Radius 相关**。所以下面全部是「按仓的算子覆盖面推断」，除第 1 条是**已证实的**。

| 排序 | 条目 | 行号 | 判据 | 状态 |
|---|---|---|---|---|
| **1** | **13d / L62 `cann-ops-competitions`** | L28 / L62 | 这是唯一"多队 × 多算子 × 官方任务清单"的大合集；其 `04_tasks/01_community-task-2026` 里**有 `08-7-radius`（4 队设计文档）、`09-36-knn-950`、`knn算子开发(950)`、`04-3-Pdist`、`docs/202608/radius_task_doc.md`（官方任务书）**、以及官方算子库 `ops-math/conversion/ball_query` + `stack_ball_query` | **已证实，且本仓已有内容副本**（见 §4，无需抓取、无需联网） |
| 2 | **12 NPUKernelBench** | L23 | 清单说明里唯一写"**每题带 answer/0/op_kernel 参考实现**"的算子集；覆盖面最广（level1-3） | 推断：可能含距离/点云类；**必须先看 `tasks/` 清单再决定**，别整仓 |
| 3 | **L29 今日澄（nan2inf/AscendC-op）** | L29 | 明确写 **S7 PdistGrad**；PdistGrad 的前向就是成对距离矩阵，与 radius 的 `d2` 计算 + 阈值 mask **同构** | 推断：能给"距离族算子"的工程经验，给不了 04 的输出契约 |
| 4 | 低 | L24(#13)、L39(#16)、L37(#14) | 获奖经验贴/视频，算子面是 Addcmul/Clip/Spence/Cross/InstanceNorm 等 | 与点云无关 |
| — | **明确无关** | L12–L20(A/B 类)、L25(13a) | 算子面：LSTM / GroupNorm / L1Loss / Softplus / Assign / Add / Greater / Softmax / Trace / Scale / Erfinv / Fills / Unpack | 无交集 |

> 🔴 **必须同时说清的一句（否则会误导出炮）**：即使这 4 份 radius 设计文档真读透了，**它们也替代不了判题机那份 `radius.py::impl`**——AGENTS 教训 5 已钉死"判题机 golden 没有公开出处"。这批文档能给的是**作者意图与工程做法**，不是 oracle。
>
> 🔴 **而且我刚核过它们的契约与 04 不同**（不是"可能不同"，是**确实不同**）：社区任务 `radius_task_doc.md` 的输出是 `edge_index [2, E]` **压缩**形式，且"超出 `max_num_neighbors` 时**随机采样**（允许非确定性）"；我们 04 是**定槽位 `[i·K,(i+1)·K)` + 未命中 `(-1,-1)` + 确定性 first-K**（`data/statements.md:497` / `:527` / `:605`）。**所以这批文档的 golden 语义不可直接照搬。**

### 2.2 「commit message 带官测耗时」「docs/official_attempts 逐次官测记录」给我们什么方法论？

清单点名的两个样本：**s7（L16，4 commits，commit message 带官测耗时）**、**Ascend-Kernels-S8（L12，`docs/official_attempts` 逐次官测记录 + `docs/local_case_workflow.md` + `docs/ascend_c_kernel_skill.md`）**，外加 **13d 里 `宇宙不怎么闪烁` 的 README（L28：版本演进 / 失败归档 / DDR 越界归因 / results 证据链 / 死路记录）**。

能迁移的三条（本月最缺的那一块）：

1. **"台账即方法论"得到外部样本确认。** 获奖/前列队伍把"**第几炮 → 官测读数**"当成一等公民（写进 commit message、单开 `official_attempts/` 目录）。⇒ 我们 `build/shotlog.tsv` 43/43 三要素齐全这件事**方向是对的**；但他们的台账是**时序 + 单一改动**的，我们的台账目前只有"包 → 读数"两列，**缺"唯一变量"列**，这正是教训 10（一次改两件事就读不出归因）在文档层的病根。
   **可执行**：给 `shotlog.tsv` 增一列 `sole_change`（例如 `seg=false` / `row1=local` / `xb=a.py[b]`），只允许**一行**内容；答不出就不许发炮。成本 0。
2. **"阴性结果"要单独归档，而不是留在 NOTES 里被后来者重打。** `宇宙不怎么闪烁` 的 README 结构（版本演进 / 失败归档 / 死路记录）就是一张**阴性结果表**。我们已有大量"中间值只能否证"的读数（0.16875 / 0.50625 / 0.70 …），但**散在 LEDGER 与被作废的 §0.4 里**。
   **可执行**：建 `ops/radius/HYPOTHESES.md`，五列：`H-ID | 唯一变量 | 读数 | 排除依据 | 残留风险`。把今晚 `v215` 的 `matched = 65 ⇒ bx₁=by₁=1` 作为第一条写进去——它是**第一个带闭式的实测**（`p = matched/4800`），也是之后所有"局部号"假设的分母前提。
3. **仪器炮（我们叫"尺子"）在他们的体系里是"逐次官测记录"的一部分，不是特例。** S8 仓把 `docs/local_case_workflow.md`（本地用例工作流）与 `official_attempts`（官测记录）**并列**，说明他们的循环是「本地矩阵 → 官测 → 回写矩阵」。
   **可执行**：`v215` 这类尺子炮的读数必须**回写 `build/covermatrix/`**，否则"本地 519 条 bx==by、K≤32"这类盲区会重复出现（AGENTS §0.0b 已登记这个盲区）。

**不能迁移的一条（关键）**：S8 那套"先用本地用例矩阵覆盖，再上机"的**前提**在我们这里不成立——本地 519 条 `bx==by` 全成立、`K≤32` 全成立，而用例 2 的 shape 每次重随机且 `bx₂,by₂ ≥ 2`（据 `v151` = 0.16875 推）。⇒ **他们的"少量提交定位维度"靠的是矩阵覆盖；我们只能靠仪器炮把维度编码进 precision。** 抄格式可以，抄节奏不行。

**"怎么写仪器炮"**：清单**没有**直接给写法（不臆造）。唯一可借的是 13d 的"归因 + 证据链"结构 ⇒ 仪器炮的验收标准应写成：**① 读数有闭式（`p = C/D`）② 不同的维度值映射到不同的 `p` ③ 有预登记的读法表（读 A ⇒ 结论 X）**。我们 `v215` 已经满足三条（`matched = 64·by₁ + bx₁`，`D₁=4800`），建议把它当模板固化。

### 2.3 未下载、只有 URL 的条目里，最值得优先抓的 3 条

> 排序原则：**先解决"读数不可归因"（当前的真正墙），再解决"参考实现"，最后才是性能**。抓法一律"先 index/README，再 sparse-checkout"，别整仓（`#12` 27 MB、`13d` 极大）。

| 优先 | 条目 | 行号 | 理由 | 预计解决哪个卡点 |
|---|---|---|---|---|
| **P1** | **#1 `heiheiha798/Ascend-Kernels-S8`** | L12 | 清单里**唯一**同时具备"获奖名次（Assign 第 3）+ 逐次官测记录 `docs/official_attempts` + 本地用例工作流 `local_case_workflow.md` + 手法 skill `ascend_c_kernel_skill.md`"的仓；单仓、体量小、可浅克隆 | **"怎么用少量提交定位失败维度"+"仪器炮怎么写"**：直接对标我们"43 炮、能对账、但读数常不可归因"的病。**不解决** golden 语义 |
| **P2** | **#12 `weich97/NPUKernelBench`** | L23 | 唯一"每题带 answer 参考实现"的 AscendC 算子集；若 `tasks/` 里有 distance / ball-query / knn 类，就是**第三方参考实现**（比 design.md 硬）。风险：题面多为常见算子，未必有点云 ⇒ **先只抓 `tasks/` 目录树 + README**，命中再 sparse 下该题 | **golden 语义的旁证**（第三套实现）；顺带 `kernel_generator/` 可看"参考实现怎么被拿来当验收" |
| **P3** | **L29 `nan2inf/AscendC-op`（`汇报/`）** | L29 | 7 篇文档里有"**v6→v20 负向实验全表**"（正是我们要的归因表格式）+ **PdistGrad 距离类算子** + hidden case 真实 shape。体量最小（7 md） | **归因表格式 + 距离族实现经验**；`hidden case4 = [23,114352,269]` 还提示"真实 shape 与本地矩阵差异极大"这一条通用风险 |

**降级/不建议抓**：
- **13d（L28/L62）降为「不用抓」**——本仓 `refs/算子库_JSONL数据集` 已含其 `04_tasks` 子树（见 §4），抓了是重复劳动。
- **#13d 里的 `ignore_same_index` 线索不要再去追**：`docs/web-hunt.md` 已就这一点做过定向网络取证并定案（"上游 `pyg_lib.radius` 的 `ignore_same_index` 是纯索引判据：x 全局序号 ≠ 查询全局序号，剔除发生在 `count++` 之前"）⇒ 再抓边际收益≈0。
- **#15/#27/#31 都是性能侧**，只在"用例 1 的 4.0× 洞"上才有用，且不在今晚队列的关键路径上。

---

## ③ 与已有情报去重

判定依据：仓内全量 grep 清单里的仓名（`cann-ops-competitions / NPUKernelBench / Ascend-Kernels-S8 / Doubleen233 / agent-plugins / ascend-operator-tackling / 电力赛对手 / nan2inf`），**除本清单自身外只在 `build/refs_jsonl/entries.tsv` 命中**；再读四个目录的 README/SKILL 标题。

| 已有情报 | 与清单的关系 | 证据 |
|---|---|---|
| `refs/radius-research/`（12 文件：`tp2-root-cause.md`、`tp2-failure-fingerprints.md`、`audit-v202-v209.md`、`queue-audit-1118.md`、`v216-blockbounds.md` …） | **零重复，互补**。它是"我们自己的读数取证"（v117b/v133 规约步长、v115 三处偏离题面、队列审计）；清单是"别人的过程"。 | `radius-research/README.md` 首段 + 文件名；清单全文 0 处 radius 关键词 |
| `refs/ascend-c-audit/`（`SKILL.md` + agents/references/scripts） | **形态重复（skill 化）、内容不重复**。我们的 SKILL 是"离线违规审查（代算/假执行/评测绕过）"；清单 #10/#11 是"long-horizon 六大失败类 / evidence-first 调优"。 | `ascend-c-audit/SKILL.md` front-matter：`description: 对 Ascend C 参赛算子的源码、Host/Kernel 分工和评分调用链做离线静态违规审查` |
| `refs/eigh-project/`（`AGENTS-旧项目交接全文.md` 65 KB、`研读笔记-前三名eigh代码.md`、`研读报告-B号-1176362.md`、`README-索引`） | **部分主题重复、对象不同**。清单 L63 `电力赛对手提交`（PR#56 dihidao `safetybelt`）与 eigh-project 同属"电力赛对手代码研读"；但 eigh-project 读的是 **eigh/pinv 提交**（B 号 = submission `1176362` 的 `linalg_eigh`），safetybelt 是**另一支队的另一算子**。 | `研读报告-B号-1176362.md` 标题即为 `linalg_eigh（submission 1176362）` |
| `refs/cannjudge-platform/`（11 篇平台文档：API/提交评测/计分/题单…） | **零重复**。清单里没有任何平台 API/评测口径文档；反过来它是我们"判题机行为"的唯一文档来源。清单里唯一沾边的是 #25/#26（reward hacking），属方法论。 | 文件清单逐一比对 |
| `refs/others/`（平台别人的 `linalg_pinv` 提交包，27 文件） | **不重复**。清单里没有任何"平台提交包"类别。 | `others/README.md` |
| `refs/ascendc-example-celu/`、`refs/ascendc-ub/` | **不重复**，清单未提。 | 目录比对 |
| `docs/01-前三名eigh代码研读-20261109.md` 等 `docs/*.md` | **不重复**：`docs/` 全量 grep 上述仓名**无命中**；`docs/01` 也未引用知乎 S1 复盘（grep `知乎|0xCC|S1|金奖` 无命中）⇒ 清单 #13 是新料。 | grep 结果 |
| `docs/final-repo-study.md` | **与 L63 同仓不同路径**：它研究的是 `atomgit.com/cann/elec-ops-inspection` 下 **final/submissioins/gcw_OTnEiQgj**（FusedDisconnectorKeypointSoftArgmax），而 L63 是 **preliminary PR#56（safetybelt）**。 | `final-repo-study.md` 首段自述与链接 |
| `docs/web-hunt.md` | **与 13d 的 `ignore_same_index` 线索重复度最高**（都走 pyg_lib 上游取证），但 web-hunt 已给出定案结论 ⇒ **清单在这条上的增量≈0**。 | `web-hunt.md` §0 一句话结论 |

**结论一句话**：**清单的 A/B/C/D 全部是"别人的仓/文章"，与我们现有的"自己的取证 + 平台文档 + 上届交接"三类情报几乎不重叠**；唯一实质重复是 **L63 电力赛对手提交**（与 eigh-project / final-repo-study 同主题）和 **L28 的 `ignore_same_index` 线索**（web-hunt 已定案）。**清单真正的增量不在"新知识"，而在"获奖队的过程台账格式"**。

---

## ④ 本轮附带发现：清单里最值钱的那一条，本仓其实已经有副本了

（不是清单的一部分，但直接决定 §2.1/§2.3 的结论，必须写下来。）

**`refs/算子库_JSONL数据集/算子库_JSONL/`**（`catalog.json`：generated `2026-11-17 21:39`，179 篇分析文档 + 24846 个源文件；`code_cann.jsonl` 157 MB + `docs_analysis.jsonl` 5.9 MB + `code_elec` 17 MB + `code_s5s6_2024` 36 MB + `code_skill` 10 MB + `index.jsonl` 12 MB）是一份**只读转换的"算子库"**，其中 `官方参考/…/3_官方算子代码/cann-ops-competitions/…` 子树 **= 清单 L28/L62 的内容树**。

我用 `build/refs_jsonl/entries.tsv`（50051 行索引，可按 path 检索）+ 自写只读抽取脚本查到的**与 04 直接相关**的命中（源文件:行号，可用 `build/refs_intel/_extract.py` 复现）：

| 内容 | 位置 | 规模 |
|---|---|---|
| 官方任务书《8月社区任务 - radius 算子开发任务书》 | `code_cann.jsonl:3963`（另有 `index.jsonl:5538` 副本） | 177 行 / 7.7 KB |
| `08-7-radius/KuaaMU/docs/design.md` | `code_cann.jsonl:4585` | 321 行 / 21.8 KB |
| `08-7-radius/gcw_HFxe2py0/docs/design.md` | `code_cann.jsonl:4586` | 548 行 / 31.0 KB |
| `08-7-radius/ty1202/docs/design.md` | `code_cann.jsonl:4587` | 479 行 / 24.6 KB |
| `08-7-radius/zhouzirui/docs/design.md` | `code_cann.jsonl:4588` | 748 行 / 40.9 KB |
| `09-36-knn-950/hyjw6` 与 `knn算子开发(950)/littlesun2007` 设计文档 | `code_cann.jsonl:4796` / `:5285` | 228 / 190 行 |
| `04-3-Pdist/桶桶罐罐` 与 `肖肖元元宝宝` 设计文档 | `code_cann.jsonl:4210` / `:4211` | 156 / 353 行 |
| 官方算子库 `ops-math/conversion/ball_query` + `stack_ball_query` 的 README（**只有 README/CMakeLists，无 kernel 源码**） | `code_cann.jsonl:15616` / `:15955` | 4.6 / 4.2 KB |
| `逐行对照_大佬代码\48_我方radius与poisson逐行.md`（电力赛我方 radius 两版 kernel 逐行对照） | `docs_analysis.jsonl:48` | 176 行 / 23.9 KB |
| 手法条目库 `sync_48.md` / `sync_73.md`（含 `K441` WholeReduceMin 双解码、`K445` Morton+SAT 剪枝、`K246–K248` UB 屏障/事件/tiling 自纠） | `docs_analysis.jsonl:115` / `:140` | 50 / 43 行 |

**这 4 份 radius 设计文档里与 04 有关的、可直接引用的事实**（原文照抄，除标注外）：

- 全部对齐 `torch_cluster.radius` / `radius_graph`、`ops-gnn` 仓、Ascend 950PR；**同批搜索**：`仅搜索同一 example 内的 x（ptr_x[example]..ptr_x[example+1]）`（KuaaMU 与 gcw 都这么写）。
- **边界条件两队不一致（这是唯一实质分歧）**：KuaaMU 写 `Σ_d (x[j,d]-y[i,d])² <= r·r`（**含边界**）；gcw_HFxe2py0 写 `Σ_d (x[j,d]-y[i,d])² < r·r`（**严格小于**）。
  ⇒ 与我们 04 题面对照：`data/statements.md:493` 是 `若 d2 <= r*r 且未被 ignore_same_index 剔除` ⇒ **我们是闭边界，与 KuaaMU 一致**。**所以"边界写错"不是用例 2 掉到 0.70 的原因**（独立地，AGENTS §0.1 的"填充率 99.4% 使半径判据几乎不生效"也指向同一结论）。
- **K 的取法**：KuaaMU 明写"按**扫描顺序前 K 个**确定性截断（与 torch_cluster CPU/CUDA 参考一致），任务书允许非确定性随机采样，集合等价为验收判据" ⇒ 与我们 `:495`「first-K 截断；不是按距离取最近 K」**同构**，可作为"扫描序前 K"这一契约的**外部旁证**（但仍不是判题机 golden）。
- **坐标系：4 份文档全都没写"输出是全局号还是批内号"** ⇒ **它们救不了 `row1` 坐标系这个卡点**（今晚 `v198` 那一发不能指望从这里拿证据）。

**可复用的只读工具（本轮新增，未改任何 `refs/` 文件）**：

```powershell
# 列出索引里所有 radius/knn/pdist/ball 相关条目
python build\refs_intel\_scan_radius.py
# 按 path 精确抽正文（HEAD 控制打印字符数）
$env:PYTHONIOENCODING="utf-8"; $env:HEAD="4000"; python build\refs_intel\_extract.py "08-7-radius"
# 扫 179 篇分析文档正文里的 radius/点云线索
python build\refs_intel\_scan_docs.py
```

---

## ⑤ 一页纸结论

1. **清单 44 条里，与本仓 `refs/` 的本地副本重合 = 0 条**；清单的"已下载"全部指向另一台机器的 `C:\Users\21670\Desktop\电力\.cannbot\竞赛情报\`（本机 `Test-Path` = False）。
2. **与 04 Radius 相关的只有 3 条**：13d（**已证实，且本仓 JSONL 已有内容副本，不用抓**）、#12 NPUKernelBench（推断，需先看 `tasks/`）、L29 今日澄（推断，PdistGrad 距离族）。
3. **他们能给的最大价值不是"radius 的 golden"，而是"过程台账的格式"**：单一改动列 + 阴性结果归档 + 仪器炮入矩阵。这三条今晚就能落地（`shotlog.tsv` 加 `sole_change` 列、`HYPOTHESES.md`、`v215` 读数回写 `covermatrix`），零风险、零额度。
4. **别为了 `ignore_same_index` 再抓**（`docs/web-hunt.md` 已定案）；**别指望 4 份 radius 设计文档解决 `row1` 坐标系**（它们没写）。
5. 清单自身有 **4 处结构缺陷**（L27 断行、L28 续行、L29 孤儿行、L62/L63 编号回绕撞号）⇒ **引用必须用行号，不能用编号**。
