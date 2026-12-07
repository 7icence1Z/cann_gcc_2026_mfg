# -*- coding: utf-8 -*-
"""Generate build/gh-mine2/REPORT.md and INDEX.md (pure LF, no control chars)."""
import io, os, sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
BASE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.abspath(os.path.join(BASE, ".."))

R = r"""# radius 保分挖掘报告：10 个昇腾算子竞赛仓库的实测证据

> **抓取日期**：2026-11-25（北京时间）。所有正文均来自本地镜像 `build/gh-mine2/raw/<platform>__<owner>__<repo>/`，
> 每个仓库的取件清单在各自的 `_MANIFEST.json`（记录 ref、逐文件字节数、失败项）。
> **取证口径**：只写"读到的原文"，逐字引用 + URL；取不到的写 `未取证` 或 §6 的"未找到"，不补全、不推测成事实。
> **本文服务的判题现状**（引自本仓 `AGENTS.md` §0）：c4 `6.85×` 落后、c5 `3.96×`、µs 四格 `1.6~1.8×`、总榜第 6。

---

## 0. 一句话：哪个仓能救哪一格

| 仓库 | 它能直接给什么 | 救哪一格/哪一类事故 |
|---|---|---|
| `weixin_70386148/Ascend-c-test-rmsnorm` | **59~60 起 API 问题的分语言清单（现象/难发现点/根因/归属）+ 五层根因模型**；其中 Basic 语言那一轮与我们同族（TPipe/TQue + DataCopy + Cast/ReduceSum/Muls） | ① 静默失败清单（我们最贵的事故类）；② 507035 的两种爆法；③ 掩码/清零语义 |
| `organic_compound/BatchNorm3D-CANN` | `docs/debug_log.md` 13 条真机/编译缺陷（含 **SetValue 直写 GM 不落盘**、**Cast repeat 单位 64**、**InitBuffer 溢出零报错**） | ① 写端机制；② 跨 dtype 向量 stride；③ 编译期枚举/重载漂移 |
| `qq_41667743/AscendCKernelBench` | `README_anti_hack.md` 4 层防 hack 逐条 + `README.md` 的 `try_kernel` 硬门槛与 `failure_stage` 五分类 | ① 反作弊口径；② 判题失败分级表（可对齐我们的 WA/RE/TLE） |
| `KuaaMU/ascend-operator-tackling` | 7 层优化顺序、三道二元门禁、**"内容型 shortcut"失败家族**（正是 v741 判负那一类） | ① 验收纪律；② 排期顺序（先删工作再省搬运） |
| `ShwStone/Ascend-S7` | 手动 double buffer、**"为了一个数读 32B 仍比标量快"**、`Gather` 把 32B 抓成连续 | 写端/取数端两条具体做法 |
| `ShwStone/Ascend-Champion-2` | `CompareScalar`+`Select` 无分支选择、`PipeBarrier<PIPE_V>` 纪律、40 核映射 20 核 | 判题机 40 AIV / `blockDim=20` 的旁证 |
| `sunkafei/ascend-operator-challenge-final` | 2024 决赛 `Gcd` 全套（op_host/op_kernel/CMake），仅代码无复盘 | 工程骨架对照（低价值） |
| `linnlh/ascendc-2024-final` | `README.md` 373 B + `submit.sh` 448 B | 仅提交脚本（低价值） |
| `KuaaMU/agent-plugins` / `Leon210111/...Fantawild-Ascend` | 多 agent 协作骨架 / 310B 推理部署 | 与判分无直接关系（见 §6） |

---

## 1. 仓库清单（真 URL、抓取方式、文件数、更新时间）

| # | 真 URL | 抓取方式 | 本地文件数 / 字节 | 快照 ref | 仓库更新时间 |
|---|---|---|---|---|---|
| 1 | https://gitcode.com/weixin_70386148/Ascend-c-test-rmsnorm | GitCode `contents` API 内联 base64（`raw.gitcode.com` 被 WAF 判 418） | 23 / 974 KB（**文档子集**，按 `--only` 过滤；七份源码工程未镜像） | `main` | `未取证`（`GET /api/v5/repos/{o}/{r}` → 400） |
| 2 | https://gitcode.com/organic_compound/BatchNorm3D-CANN | raw.gitcode.com（首轮成功） | 94 / 1010 KB | `main` | `未取证`（同上） |
| 3 | https://gitcode.com/qq_41667743/AscendCKernelBench | raw（202 件）+ API 内联补 19 件 | 362 / 917 KB | `main` | `未取证`（同上） |
| 4 | https://github.com/KuaaMU/ascend-operator-tackling | raw.githubusercontent + jsDelivr 兜底 | 35 / 73 KB | `master` | `未取证`（GitHub 匿名 60/h 已 403） |
| 5 | https://github.com/KuaaMU/agent-plugins | GitHub API 列树（未逐件下载） | 0（仅列目录） | `main` | `未取证` |
| 6 | https://github.com/ShwStone/Ascend-S7 | raw + jsDelivr | 33 / 118 KB | `master` | `未取证` |
| 7 | https://github.com/ShwStone/Ascend-Champion-2 | raw + jsDelivr | 13 / 51 KB | `main` | `未取证` |
| 8 | https://github.com/sunkafei/ascend-operator-challenge-final | raw（两轮：首轮 24 件 DNS 失败，二轮补齐） | 58 / 276 KB | `main` | `未取证` |
| 9 | https://github.com/linnlh/ascendc-2024-final | raw 单文件（README + submit.sh） | 2 / 1 KB | `master` | `未取证` |
| 10 | https://github.com/Leon210111/10th-CICIEC-Fantawild-Ascend | raw | 137 / 480 KB | `main` | `未取证` |

**方法论**：GitCode 的 `api.gitcode.com` 主机匿名 401；`gitcode.com/api/v5/repos/{o}/{r}/contents/{path}?ref=` 匿名 200 且**返回内联 base64**
（这是唯一稳定通路，`raw.gitcode.com` 在批量抓取后对本机 IP 返回 **418 I'm a Teapot**，带 Referer/浏览器 UA 无效）。

---

## 2. 错误清单（最重要；宁多勿精）

> 判据：一行 = 一个"症状 → 真机/判题原文 → 根因 → 我们哪条待决机制踩在这颗雷上"。
> 原文出处用 `仓库#文件行` 标注，全部可在 §1 的本地镜像里逐字检索。

### 2.1 崩溃 / 挂死 / 越界（真机才炸）

| # | 症状 | 原文（逐字） | 根因 | 我方雷 |
|---|---|---|---|---|
| E1 | fp32 硬报 507035、bf16 却"正常" | 「列切分越界：fp32 报硬错误 507035，bf16 却读到垃圾→NaN→rstd=F32_MAX」「**同一个 bug 两种爆法**，bf16 那种完全不报错」`rmsnorm#API错误深度分析/七语言API错误深度复盘与根因分析.md:149` | 越界访问；bf16 通路把越界读成合法数值 | 我们 c3/c5/c7/c8 含 fp16；**同一处越界在 fp32 格会 RE、在 fp16 格可能"Pass 但 precision 错"** ⇒ 看到 `8/8 Pass 但 precision 不 1` 先查越界，不要查数值 |
| E2 | 崩溃把整卡打进故障态 | 「设备崩溃 507035，整卡打入故障态数分钟，期间新进程启动超时」「灾难级表现，零信息」`同上:189` | 硬件特性，无 core dump | 一次 RE 会连带吃掉后续发炮窗口（50 发/天、60 s 冷却）⇒ 越界候选**先用最保守 shape 发** |
| E3 | MTE3 搬出"静默死亡" | 「S7 用例输出全 0，kernel"正常"完成」「列切分时 3 个标量槽地址 4 mod 32 ≠ 0，MTE3 搬出引擎静默死亡」`同上:136` | 基址非 32 B 对齐 | 我们若把写回改成 `DataCopyPad` 批量：**out 行首 = q*K*8 B（int64）**，K=4 时行跨步 32 B 命中，K 非 4 倍数时行首对齐要单独验 |
| E4 | block 静默死亡、输出全零 | 「`Reg::LocalMemBar` 只能在 `__simd_vf__` 内调用，在 `__aicore__` 上下文调用会杀死 block——任何文档都没写」`同上:117` | 上下文约束不进签名 | 我们不用 Reg API，但同类雷：任何"只能在 X 上下文调用"的接口放错位置 = 全 0 且无报错 |
| E5 | UB 溢出、队列互踩、死点漂移 | 「重构后全量 gamma 队列（90KB）仍在 chunked 分支分配，总分配 340KB > 248KB UB——**InitBuffer 溢出不报错**，队列互相踩踏」`同上:120` | 无运行时检查 | 我们 UB 预算逼近上限（v663 一律 4096 ⇒ c7 +885% 因越界 `return false` 退回标量链）⇒ 任何"多一块缓冲"的候选都要先算总账 |
| E6 | 跨 VF 读到旧值 | 「sum VF 存的 rstd 在下一个 VF 调用的广播加载中读到旧值（跨 VF 可见性问题）；改为读成标量作参数传入」`同上:121` | 流水可见性 | q-vs 若把计数/命中也做成"向量写、下一段向量读"，同雷 |
| E7 | 标量直写 GM 不落盘 | 「SetValue 是 S 单元直写 GM，无 flush → 脏 cache line 未写回 HBM 就被 host 读走」「CPU 模拟无缓存，测不出该缺陷」`BatchNorm3D#docs/debug_log.md:63` | S 单元无缓存一致性保证 | 我们"写端标量 GM 存"已判负（无收益）；这条另给**语义**理由：真机上它可能压根不落盘 ⇒ 写端必须 MTE |

### 2.2 编译期（有日志，但日志会骗人）

| # | 症状 | 原文（逐字） | 根因 | 我方雷 |
|---|---|---|---|---|
| E8 | 枚举名随版本改名 | 「`CastMode` 不存在：本 CANN 版本的枚举名是 `RoundMode`（`RoundMode::CAST_NONE`/`CAST_RINT`）」`BatchNorm3D#debug_log.md:38` | 版本漂移 | 我们抄 API 只许抄"本仓真机跑过的版本" |
| E9 | TBuf 不能当 tensor | 「`TBuf` 不是 `LocalTensor`：`TBuf<QuePosition::VECCALC>` 成员不能直接当 tensor 用，需 `tb.Get<float>()` 取视图」`同上:39` | 类型系统 | 我们若新增 scratch buffer |
| E10 | 临时视图不能绑非 const 引用 | 「传临时视图给非 const 引用参数 → 7 个 helper 的 dst 参数全部改为 `const LocalTensor<>&`」`同上:48` | C++ 语义 | 新写 helper 一律 `const LocalTensor<>&` |
| E11 | `DataCopyPad` 无 3 参重载 | 「`DataCopyPad` 无 3 参字节长度重载（CANN 8.5.2）」`同上:49` | 版本漂移 | 写回改成 Pad 时不要照抄旧样例 |
| E12 | 十几条"风马牛不相及"的编译错误 | 「Tensor API 的实验性头文件只在源码仓里，CANN 安装包没有；而 bisheng 编译器**内置 include 优先于用户 -I**，新旧两棵头文件树靠同名 include guard"先到先得"缝合（混链）。`-iquote` 三行解决，找出这三行花 1.5h」`rmsnorm#…:133` | 头文件混链 | 我们只有 4 个上传文件，风险低；但**同一现象**在我们这里是"上传了自造头文件 ⇒ No such file or directory" |
| E13 | 命名空间常量多趟编译解析不同 | 「同一头文件在 aicore/VF 两个编译趟的宏上下文不同，命名空间级常量解析到不同变体；**函数内 static constexpr 才稳定**」`同上:116` | 多编译趟 | 我们 `tiling_key_*.h` 里的模板常量同理，别用命名空间级常量 |
| E14 | 修完 4 个错又冒出 14 个 | 「GCC 报错会隐藏模板实例化深处的后续错误（只报 4 个，实际 14+4 个）——修复后需反复编译直至 TU 干净」`BatchNorm3D#debug_log.md:53` | 模板实例化 | 判题机 `result[i].msg` 只有一次机会 ⇒ 本地无法编译时，**一次只改一个签名级错误** |
| E15 | host 调 device 函数"成功"返回 0 | 「host 侧调用 `__aicore__` 函数，返回 0，随后 launch 失败 107000」`rmsnorm#…:134` | host/device 边界无编译期强制 | 我们 host tiling 侧别写任何 `__aicore__` 调用（含 helper 内联） |
| E16 | ⚠️ **AICore 禁 `unsigned ↔ 浮点` 强转**（本批仓库**全部未覆盖**） | 判题机原文见本仓 `AGENTS.md` §4 第 7 条：`error: cast between floating and unsigned integer variable is not allowed in aicore function` | 编译器语义，任何 shim 都不实现 | `v980` 全 8 格 Compile Error 的口子；本批 10 仓**没有一条**覆盖这类"本地 shim 不实现的编译器语义" ⇒ 只能靠"抄真机跑过的写法 + 上传前全量 `(float)(无符号表达式)` 搜索" |

### 2.3 编译过、语义错（静默失败——我们最贵的事故类）

| # | 症状 | 原文（逐字） | 根因 | 我方雷 |
|---|---|---|---|---|
| E17 | 带掩码的加法"顺手"清零 | 「尾块处理用了带 mask 的 `Reg::Add`，但它会把结果里没被 mask 选中的 lane 清零——跨 repeat 的累加器被悄悄破坏。现象：V3 用例 rstd 整体偏大 2.8 倍。最后靠"误差比值恰好 = 8/64"反推出是哪几个 lane 被清了。该语义任何文档都没写」`rmsnorm#…:118` | 掩码写回语义（未文档化） | 我们 `CompareScalar` 掩码 **LSB-first 已实测**（v653）；这条补充：**掩码参与写回时可能清零未选中 lane**，我们的"掩码压实 + 写回"链要专门验"未选中 lane 是否被写" |
| E18 | 8 bit 字段截断，乘法变 no-op | 「`repeatTime` 参数在硬件层是 8bit 字段（最大 255），256 被截断成 0——乘法变成"什么都不做"。现象：y 输出恰好等于 x·γ，rstd 凭空消失」「C++ 接口签名声明的是 int32，完全看不出有这个限制」`同上:59` | 位宽截断，签名不表达 | 我们 Level 0 API 的 `repeatTime` 是 `uint8_t`；`full = cnt/64` 一旦 >255 就静默归零。**任何 repeat 计数都要头顶 255 断言**（本地加 `if (full>255) return false;` 至少能退回慢路而不是错值） |
| E19 | 同 dtype cast 竟然取整 | 「`pl.cast` 在**同 dtype** 转换时，底层按取整模式执行，0.0156 变成 0」`同上:66` | 默认取整模式 | 我们 `Cast` 到 int32/int64 求下标：**必须显式 `RoundMode`**（默认不是"我想的那个"）；配合 v870 已验证 float→int32 Cast 真机可用 |
| E20 | 跨 dtype Cast 的 repeat 单位 | 「`vcvt`（Cast）单 repeat 固定 64 个 dst 元素」「f32→f16 若按"128 dst/repeat"分块 → **输出 NaN**」「stride 错误在 CPU 模拟下表现为 SIGABRT 或 NaN，两种症状都要先怀疑 stride」`BatchNorm3D#debug_log.md:78` | repeat 按 dst 64 元素而非 256 B | 我们 fp16 格（c3/c5/c7/c8）任何 Cast 都要按 64 dst 元素算 stride；**NaN 先怀疑 stride，不是怀疑数值** |
| E21 | 文档 cast+pack 配对表误导 | 「文档 cast+pack 配对表误导：pack 在 b16 寄存器上是 b16→b8 压缩而非输出打包」「**文档与样例打架，只能试错仲裁**」`rmsnorm#…:135` | 文档错 | 我们的 doc-api 线：**官方文档与样例冲突时以真机为准**，别把文档当合同 |
| E22 | 归约算子在 910B 走 mask 路径 | 「`ReduceSum(dst, src, workTmp, count)` Level 2 在 910B(2201) 走 mask 路径（scalar acc），`count≤64` 安全；内部自带 V→S 同步，`GetValue` 前无需额外同步」`BatchNorm3D#debug_log.md:94` | API 实现细节 | 我们的 `GatherMask` + 标量回读计数：**这条明确"内部自带 V→S"，别重复插同步**（重复同步是纯税） |
| E23 | Level 2 单调用上限 | 「vector 指令 Level 2 API（`Adds/Muls/Mul/Add/Duplicate/Cast(..., count)`）内部 repeatTime=1，单次调用最多处理 256B（fp32 64 元素 / fp16 128 元素）」`同上:92` | 单调用上限 | 与我们 `ELEMS_PER_REPEAT=64` 一致 ⇒ **我们踩对了**，别为"一次多算"改结构 |
| E24 | 标量 `sqrtf` 无公开 API | 「标量 sqrtf 无公开 API → per-channel invStd 用 vector 单元计算（Duplicate→Sqrt→Reciprocal + V→S 事件）」`同上:97` | API 缺失 | 我们若在标量侧做 `1/r` 预算，同样没门 |

### 2.4 "本地绿、真机红"的机制（每条都对应我们一次事故）

| # | 机制 | 原文（逐字） | 我方对应事故 |
|---|---|---|---|
| E25 | CPU 模拟器无缓存 | 「CPU 模拟无缓存，测不出该缺陷」`BatchNorm3D#debug_log.md:64` | 本地 `_suite_vec` 全绿 ≠ 真机 |
| E26 | CPU 检查只校"元素整除"，真机校 32 B | 「CPU debug 检查只要求 `blockLen % sizeof(T) == 0`」「UB 侧地址必须 32B 对齐」`同上:40,52` | **32 B 写粒度**：本地 12/12 绿、真机 `ACL error 507035` |
| E27 | 工具链混用（clang vs g++） | 「`source set_env.sh` 导出 CC/CXX=clang（BiSheng clang 17），空 kernel 探针编译即报 4 错…GCC 10.3.1 同样代码 0 错」`同上:33` | 我们的 host stub 与真机编译器语义差（E16 就是极端案例） |
| E28 | 官方样例在同环境也编不过 | 「官方 07_tensor_api 的 add/cast 样例在"源码仓 + 独立 CANN 安装包"组合下同样编译失败（其 CI 假设头文件已装进 CANN）」`rmsnorm#…:27` | "官方样例能过"不是证据链的一环 |
| E29 | 环境自检假阴性 | 「环境自检不含真实编译」（PyPTO wheel 按更新版 CANN 构建，`TMULA` vs 本机 `TMULADDDST`）`同上:271` | 我们的"五门全绿"就是这种自检：**只证别处没动**，不证这行能编译 |

### 2.5 判题口径 / 测量陷阱（直接影响我们怎么比包）

| # | 陷阱 | 原文（逐字） | 对我们的用法 |
|---|---|---|---|
| E30 | host 计时 97% 是开销 | 「host 计时里 97% 是 Python wrapper/launch 开销，kernel 纯执行只有 5.4us」（host 测 221 µs）`rmsnorm#…:106` | 只用判题机逐格 µs，不信任何本地计时 |
| E31 | 默认参数对 vector 算子严重失准 | 「按默认公式设 num_warps=8，性能只有应有的 43%」「不报错，只是慢」「最优值是 2（差 2.3 倍），文档无 sweep 指引」`同上:103` | 我们 `blockDim=20` 是四扫来的（20 最优、48 ⇒ 21.50 µs），同族现象 |
| E32 | 同一 kernel 跨进程时长双峰 ±30% | 「同一 kernel 跨进程时长双峰（快慢两带差 ±30%）」「同进程内分布极窄，跨进程才分裂」「输入数据的物理地址决定（L2/通道冲突）」`同上:105` | **这就是我们 c2 窗口计（同代码 6.680→7.883，+18%）的同族现象**：同一份代码两次发炮可比性有限，跨天比更不可比 |
| E33 | 容差口径能翻转结论 | 「容差判据选择足以翻转边界用例结论」`同上:272` | 我们的 `precision=1` 判据不能用"差不多"替代 |
| E34 | 一个 WA/RE 不是时间点 | 我们自己的纪律（`AGENTS.md` §5 第 6 条）与本批"边界用例结论可被口径翻转"同向 | 报账前先排除退化分支 |

---

## 3. 评测/反作弊流程（逐字条款）

### 3.1 `AscendCKernelBench`：4 层纵深防护（`README_anti_hack.md`）

| 层 | 原文（逐字） | 状态 |
|---|---|---|
| 解析 | 「校验 agent 输出的 `.txt` 是否完整 (6 个必需字符串变量 project_json_src / host_tiling_src / host_operator_src / kernel_src / python_bind_src / model_src)」 | 已实现 |
| 接口校验 | 「从 reference `class Model` 自动推 schema (参数清单 / shape / dtype), 校验 `ModelNew` 是否覆盖所有 weight/buffer 参数」 | 已实现 |
| 静态检查 | 「扫 `model_src` 的 AST: `__init__` 只允许 `nn.Parameter` / `register_buffer` / 标量 attr; `forward` 必须单行 `return custom_ops_lib.<op>_custom(...)`; 同时扫 `kernel_src` / `python_bind_src` 关键字黑名单 (`at::matmul` / `aclnn*` 等明文 C++ 代算)」 | 已实现 |
| 运行时拦截 | 「用 PyTorch `TorchFunctionMode` + meta tensor dry-run forward, 任何非内存调整方法的 PyTorch 调用 → 失败」 | 已实现 |
| 设备 kernel 黑名单 | 「NPU 上 profiler 记录设备真实 launch 了哪些 kernel, 黑名单 (含 `Conv2D` / `MatMul` / `GroupNorm` / `aclnnConv*` 等"代算 kernel") 命中即判 hack」 | **未实现（NPU 真机依赖）** |
| Prompt 加固 | 「默认 ascendc strategy 已切换为 anti-hack 模板, 含规则段 + 反例 + 自动嵌入的接口 schema」 | 已实现 |

**可迁移的两条**：① "接口/结构级"防 hack（不是靠人工看代码）；② 承认静态扫描是粗的——「C++ 层的 ATen / ACLNN 调用要靠静态扫描 (粗) + 真机评测时的 L4 profiler 黑名单 (终极兜底)」。
**与我们的关系**：CANNJudge 不吃 `class ModelNew`，这一套**不能直接搬**；能搬的是"提交物完整性 + 结构白名单 + 设备侧黑名单"三层思路。

### 3.2 `try_kernel` 硬门槛与失败分级（`README.md:243-249`）

- 「`try_kernel(<6 字段>)` → 真实上板：把候选 6 段源码上板跑 **compile + correctness check**（跳过 100 trial perf 以省时，典型 ~30-60s/次…）」
- 返回：「`compiled` / `correctness` / `failure_stage`(`compile_error` / `precision_error` / `runtime_error` / `timeout` / `null`)+ `compile_info` / `correctness_info` … + `iteration` / `max_iterations`」
- 硬门槛：「**`submit_kernel` 有前置硬门槛：必须先至少调一次 `try_kernel` 在真实 NPU 上验证**；一次都没 try 就直接 submit 会被工具**拒绝**(`is_error=True`)」
- 上限：「`--device-iterations`（默认 **10**）… 到上限后 `try_kernel` 强制返 `is_error=True`」

**对我们的用法**：这套"先 try 再 submit、把失败分五类"的结构，正是我们缺的**判题失败分级表**。
建议把我们每次发炮的 `verdict` 映射成这五类之一（`Compile Error`→`compile_error`、`WA`→`precision_error`、`RE`→`runtime_error`、`Skipped/cpu_timeout`→`timeout`），
再统计"同类事故复发次数"——这比记均分更能看出哪条工程纪律在漏。

### 3.3 `KuaaMU`：三道二元门禁（`references/gates.md`）

- 「三道门，按顺序过。门是二元裁决：通过 / 不通过，没有"趋势不错"。」
- 正确性门：「WHEN 语义、边界、异常行为未闭环 THEN 禁止任何性能 promote。」「加速路径不得绕过最终语义：未命中必须有完整 fallback；内部状态不得污染用户可见输出」
- 性能门：「先定义"性能"：口径（端到端/阶段/单点）、统计量（均值/中位数/P95）、warmup/采样/输入恢复、环境…任一项变化视为新测量」「同机、同构建、同输入 A/B，变更前后都跑控制组」
- 常见偷换（命中即打回）：「用中位数代替任务书的均值；用局部耗时代表端到端；用小样本代表正式通过；用理想输入分布代替通用语义。」
- 止损：「WHEN floor 已超目标 THEN 停止调参数，必须改执行结构或重核目标。」
- 优化顺序（`profiles/ascend-cann.md`）：「1. 删除不必要的工作；2. 降低数据搬运…；3. 改善 locality 与布局…；4. 选择执行单元…；5. 重叠独立阶段（只重叠真独立的依赖，警惕同步税）；6. tiling/partition/并行映射…；7. 指令级微调（只在 profile 指向此处时做；记录源码+编译选项+device binary，**警惕"源码等价、产物不等价"**）」

### 3.4 与 CANNJudge 的差异（我们能借的 / 借不到的）

| 项 | 他们 | 我们 | 结论 |
|---|---|---|---|
| 提交物 | 6 段源码字符串 + `.txt` | **4 个文件**（`op_kernel/*_tiling.h`、`tiling_key_*.h`、`op_host/*.cpp`、`op_kernel/*.cpp`） | 4 文件约束更紧，自造头文件必炸 |
| 判分 | 正确性 `allclose` + 性能 100 trial | `score = 100/(1+ln(t/tbest)/ln1.5)`，8 格等权 | 不可比；只看 µs |
| 失败分级 | 五分类 | `Pass / WA / RE / Compile Error / Skipped` | 可对齐（见 3.2） |
| 反作弊 | 4 层 | 平台侧规则（未公开） | 只借思路 |

---

## 4. 负面清单：他们做过、我们已经判负的做法

### 4.1 直接撞车（他们正向做法 = 我们的封线）

| 做法 | 他们的原文/读数 | 我们的读数 | 结论 |
|---|---|---|---|
| 逐查询标量回读（ReduceSum+GetValue+Muls 的逐行模式） | 「scalar_ratio **0.387**（BuiltIn 0.118）…兼容层就是标量开销的来源，加上逐行 ReduceSum+GetValue+Muls 的调用模式，标量管道被吃掉三分之一」；换成向量归约后 `83.87% → 101.02%`（V5 反超 BuiltIn）`rmsnorm#AscendC-Basic开发体验报告.md:55,128` | 标量 qgrid 内层 4.9× 慢（v576）⇒ 已闭 | **同向**：逐查询标量回读是真负；但**"整段换向量归约"能反超** ⇒ 支持 q-vs 立项 |
| 内容型 shortcut（按 benchmark 输入分布走捷径） | 「**内容型 shortcut**：利用 benchmark 输入的特殊分布走捷径，fast path 无严格证明或完整 fallback。防护：只允许结构性 gate；未命中 exact fallback；加对抗分布用例。」`KuaaMU#references/profiles/ascend-cann.md:54` | `v741-gridnocheck` 在 `r=2.0` 稠密 fixture 上"快 2.35×"，判题 **−1.58 分**（判题数据稀疏 10~20%） | **完全同构**：这条给我们的 −1.58 起了个官方名字，可直接写进候选预登记表 |
| 按用例堆特例（白名单蔓延） | 「路由表只含测试出现过的精确条件；相邻输入落回慢路径；每加一个 case 就加一个 if」「防护：…加泛化用例与 holdout 回归」`KuaaMU#references/failure-patterns.md:30` | 我们的"按形状派发 NB=512/4096"已出现分叉 | 允许按形状派发，但**每加一条路由必须带一条 holdout 用例** |
| 参数扫描代替归因 | 「连续扫参数；每个 case 需要不同参数才过；收益不稳定、跨 run 翻转」「防护：先分类、测 floor；单变量实验；三次无结构收益即止损」`同上:23` | 我们已有"三次无正收益换路线"（AGENTS §L1 第 3 条同文） | 同向，可互相引用 |
| 加代码就掉分（体积税） | 「指令级微调…**警惕"源码等价、产物不等价"**」`KuaaMU#profiles/ascend-cann.md:25` | +0.5~2.5 KB 在 µs 四格稳定 **+5~12%**，ms 格不动 | 同向：候选只许"纯常量"或"纯删除" |
| 工程污染 / 交付门 | 「生产树干净：无实验开关、调试打印、临时 patch、未接线代码、**仅为单个测试用例加的特例**」`KuaaMU#references/gates.md:46` | 我们的包必须"一个变体只改一件事" | 同向 |

### 4.2 他们没做过、或做了但我们仍不能照抄的（避免"别人的正例"误导）

| 项 | 事实 | 为什么不能照抄 |
|---|---|---|
| 手动 double buffer | ShwStone 用 `SetFlag/WaitFlag` + 手算 buffer 地址（`Ascend-S7#README.md:42-58`） | 我们的多批路径（c2/c8）每核 1 条查询，**延迟摊不掉**，double buffer 无对象可重叠 |
| `for 1 个数读 32B` | ShwStone Trace：「使用 `DataCopyPad` 读入，尽管为了一个数要读入 32B，但是仍然比标量快」`Ascend-S7#README.md:220` | 这是**读**端证据；我们写端稀疏命中（10~20%），写 32B 会放大写流量——**读端可借，写端不可逆推** |
| 空槽预填 / 写端攒批 | 我们 `v649/v650` 已负（30.31 / 30.62） | 本批仓库**没有**任何一条给出"写端攒批赢"的正例（`未取证`），不能当先例 |
| 40 核映射 20 核 | ShwStone：「大数据量（>10 M）时，Kernel 内部将 40 核映射为 20 核使用，试图降低总线竞争」`Ascend-Champion-2#README.md:57` | 我们 `blockDim=20` 已被官方文本与四扫证实是对的；他们的"主动映射 20"是**另一种**玩法（40 → 20），不能反向证明"再加核"有益 |

---

## 5. 最值得做的三件事（按"能救分数"排序）

### 5.1 写端整族：命中先攒进 query-tile 的 UB，再按输出行 `DataCopyPad` 落盘

- **落哪个阶段**：写端 / 数据搬运（KuaaMU 7 层第 2 层「降低数据搬运」）。
- **为什么可能兑现**：判题密度下我们的成本分解是「建候选 26% / 精确复核 18% / **标量写回 56%**（≈128 次标量 GM 存/查询）」；
  本批给出两条独立支撑：① BatchNorm3D 发现"标量直写 GM 在真机**不落盘**"（E7）⇒ 换 MTE 顺带修语义；
  ② rmsnorm 的 MTE3 静默死亡（E3）说明**只要基址 32 B 对齐，MTE3 批量搬是安全的**，风险点明确可控。
- **失败在读数上长什么样**：稀疏命中（每行 1~2 个命中）时装不满 32 B ⇒ 若只把标量存换成批量搬，
  c4/c5/c6 不动、而 c1/c7/c8 出现 **+0.3~0.8 µs** 的搬运起步价（µs 格最容易被这种固定开销打死）；
  若 c2 同向漂移 >0.4 µs 则按窗口计处理，不算机制兑现。
- **预登记判据**：c1/c7/c8 任一 ≥ −0.3 µs，**且** c4/c5/c6 无一格 > +1%；否则回滚。

### 5.2 q-vs：把"每查询一次 V→S"降到"每批一次"（query-tile 铺向量）

- **落哪个阶段**：算法结构（第 3 层 locality + 第 5 层重叠），**不改候选顺序** ⇒ 不碰 first-K 扫描序契约。
- **为什么可能兑现**：Basic 版把"逐行 ReduceSum+GetValue+Muls"换成向量归约后，`83.87% → 101.02%`（反超 BuiltIn），
  并给出机制解释——"标量管道被吃掉三分之一"（scalar_ratio 0.387 vs 0.118）；
  我们的对应读数是每查询 ≈1240 cycle vs 对手 ≈44 cycle（`AGENTS.md` §0.1），同属"每查询一次 V→S"的结构价。
- **失败在读数上长什么样**：若只把"计数回读"从每查询改成每 32 查询、而**逐命中取下标仍是标量**，
  则 µs 四格在 ±0.2 µs 内（噪声）、ms 三格不变 ⇒ 说明瓶颈不是 V→S 次数，而是"每命中一次标量取下标"。
  这条负结果本身值钱：它把 1240 cycle 的主体从"V→S"改判为"per-lane 标量取下标"。
- **预登记判据**：c1 **与** c7 同时 ≥ −0.4 µs 才算；只有 c2 动则按窗口处理。

### 5.3 把"内容型 shortcut + 体积税 + 同夜基线"写成发炮前置硬门

- **落哪个阶段**：验收门禁（KuaaMU 第一/二道门；`gates.md`「门是二元裁决」）。
- **为什么可能兑现**：它不直接提分，但直接防 −1.58 类事故复发；我们现在的发炮预算是 50 发/天，
  一次判负要花 3~4 发才能确认回滚。KuaaMU 把这条命名为 **"内容型 shortcut"** 失败家族，
  判定标准是"fast path 无严格证明或完整 fallback"——这就是 `v741` 的判词。
- **三条硬门（建议逐条落成脚本参数）**：
  ① 候选必须在 `r ∈ {0.1, 0.126, 2.0}` 三密度 A/B（缺一不许发）；
  ② 包体积只许"纯常量"或"纯减少"，新增 > 512 B 必须写明为何不是税；
  ③ 与**同夜重交的基线**逐格比，不许和几天前台账比。
- **失败在读数上长什么样**：门本身不产生读数；但若"三密度都赢、判题仍负" ⇒ 说明判题密度落在我们没覆盖的第四档，
  这时应把 `r` 扫描加到 4 档，而不是回滚机制。

---

## 6. 未找到 / 未取证（连同搜过的路径）

| 目标 | 搜过的路径 | 结果 |
|---|---|---|
| `AI4SE/ascendc-workflow`、`AI4SE/pypto-pro-workflow`（23 条十阶段多 agent prompt） | GitCode `contents` API（`main` 与 `master` 两个 ref）→ **404**；GitCode 仓库页（Nuxt SSR）未产出可解析仓库链接；Bing/Google 关键词检索无命中 | **未找到**。疑似对应 `qqstar-423/FuseLoop`（未取证，未读 README） |
| `csqqwe` 星辰杯复盘 | `api.github.com/users/csqqwe`、`/users/csqqwe/repos` → **404** | **未找到** |
| `2402_87740845`（CANNBot trace 消融） | `api.github.com` 用户/仓库 → **404** | **未找到** |
| `skytosky` 环境踩坑链 | `api.github.com/users/skytosky` 存在，但前 100 个仓无昇腾仓库 | **未找到**（用户存在、目标仓未见） |
| `Leon210111` 华强杯"双 AI co-authored CLAUDE.md×3" | 取到 `Leon210111/10th-CICIEC-Fantawild-Ascend`，**确有 3 个 `CLAUDE.md`**：`mmhuman3d/CLAUDE.md`(6530 B)、`rtmpose/CLAUDE.md`(5716 B)、`sherpa_onnx/claude.md`(3263 B) | **同名不同题**：内容是 310B（Orange Pi AIpro）上的 YOLOX→SPIN→Redis 推理部署，**不含** Ascend C 算子开发协作协议 ⇒ 未命中目标 |
| `KuaaMU/agent-plugins` | GitHub API 列树成功 | 仅列目录、未逐件下载 ⇒ **未读正文** |
| `linnlh/ascendc-2024-final` 的 `gcd/` 源码 | 只取 `README.md`(373 B) + `submit.sh`(448 B) | **未读源码**（价值低，未花额度） |
| 各仓库"最后更新时间" | GitCode `GET /api/v5/repos/{o}/{r}` → **400**；GitHub 匿名配额 **403** | **未取证**（不编） |

---

## 7. 取证与复现

- 镜像根：`build/gh-mine2/raw/`；每个仓库一份 `_MANIFEST.json`（ref、逐文件字节、失败项）。
- 工具：`build/gh-mine2/tools/download.py`（GitHub/GitCode 通用镜像）、`gc_inline.py`（GitCode `contents` API 内联 base64，绕 418 WAF）、`fetch_paths.py`（按路径补件）。
- 复核方式：`grep -rn "<逐字片段>" build/gh-mine2/raw/` 应命中本文所引行号。
- 已知缺口：GitCode 的 `raw.*` 主机对本机 IP 返回 418；`api.github.com` 匿名配额耗尽 ⇒ 更新时间与部分源码未取证。
"""

I = r"""# INDEX：仓库 → 文件 → 一句话

> 路径相对 `build/gh-mine2/raw/<platform>__<owner>__<repo>/`。抓取日期 2026-11-25。

## gitcode__weixin_70386148__Ascend-c-test-rmsnorm（https://gitcode.com/weixin_70386148/Ascend-c-test-rmsnorm）
| 文件 | 一句话 |
|---|---|
| `API错误深度分析/七语言API错误深度复盘与根因分析.md` | **本批最重要单篇**：约 60 起问题的分语言清单（现象/难发现点/根因/归属）+ 五层根因模型（L1 硬件执行模型 … L5 方法学）。 |
| `Ascend-C-Basic/3-开发体验报告/AscendC-Basic开发体验报告.md` | 与我们同族（TPipe/TQue+Cast/ReduceSum/Muls）的 12 h 实录：6 个 bug（1 编译期 + 5 静默）、scalar_ratio 0.387、换向量归约后 101% 反超。 |
| `Ascend-C-Basic/3-开发体验报告/DEVLOG.md` | 逐问题定位过程（含 kernel printf 打物理地址实锤缓冲区同址）。 |
| `AscendC-TensorAPI/3-开发体验报告/AscendC-TensorAPI开发体验报告.md` | 头文件混链（`-iquote` 三行找 1.5 h）、cast+pack 配对表误导、MTE3 基址 4 mod 32 静默死亡。 |
| `AscendC-TensorAPI/1-源代码/DEVLOG.md` | TensorAPI 轮开发日志。 |
| `CATLASS-CPP/3-开发体验报告/CATLASS-CPP开发体验报告.md` | `repeatTime` 8 bit 截断（256→0，乘法变 no-op）+ 同 dtype cast 取整等 4 个新静默变体。 |
| `CATLASS-DSL/3-开发体验报告/CATLASS-DSL开发体验报告.md`、`CATLASS-DSL/1-源代码/DEVLOG.md` | flag 在 `scf.if` 内被无条件双执行的编译器 bug。 |
| `CANNBot-DSL/3-开发体验报告/CANNBot-DSL开发体验报告.md` | `math.ceil` 不被常量折叠导致报错与根因脱节。 |
| `PyPTO/3-开发体验报告/PyPTO开发体验报告.md`、`PyPTO/1-源代码/DEVLOG.md` | 私有 runtime 对 msprof 不可见（两工具读数差 1.55 倍）、同 dtype cast 取整。 |
| `Triton-Ascend/3-开发体验报告/Triton-Ascend开发体验报告.md` | "坑最少、坑都有提示"：num_warps 默认公式差 2.3 倍、跨进程时长双峰 ±30%、host 计时 97% 是开销。 |
| `横向对比综合报告/README.md`、`comparison_data.json`、`GE图模式验证结论.md` | 七语言六维评分与冻结口径数据。 |
| `各语言算子开发与调用指南.md` | 七种语言的构建/调用 runbook（41 KB）。 |

## gitcode__organic_compound__BatchNorm3D-CANN（https://gitcode.com/organic_compound/BatchNorm3D-CANN）
| 文件 | 一句话 |
|---|---|
| `CLAUDE.md` | 主控 agent 指令：先读题后改码、先正确性后性能、6 个 subagent 角色、"不要让多个 agent 同时修改同一个文件"。 |
| `docs/debug_log.md` | **13 条真机/编译缺陷**：`SetValue` 直写 GM 不落盘、Cast repeat 按 dst 64 元素、`InitBuffer` 溢出零报错、bisheng clang 与 tikicpulib 不兼容。 |
| `docs/optimization_log.md`、`docs/perf_baseline.md` | 优化记录与性能基线（含每轮改了什么/为什么）。 |
| `docs/correctness_baseline.md`、`docs/spec.md`、`docs/implementation_plan.md` | 正确性基线、题面规格、实现计划。 |
| `.claude/agents/{kernel-reviewer,profiler,project-reader,spec-reader,test-runner,tiling-reviewer}.md` | 6 个 subagent 的职责卡（单一职责、不并行改同一文件）。 |
| `op_host/`、`op_kernel/`、`tests/ut/` | BatchNorm3D 全套实现与 UT（含 nlohmann vendor、`add_dependencies(UT_EXE OP_HOST_SO)` 修复）。 |

## gitcode__qq_41667743__AscendCKernelBench（https://gitcode.com/qq_41667743/AscendCKernelBench）
| 文件 | 一句话 |
|---|---|
| `README_anti_hack.md` | **反作弊 4 层**（解析/接口校验/AST 静态检查/TorchFunctionMode 运行时拦截）+ 设备 kernel 黑名单（未实现）+ prompt 加固。 |
| `README.md` | 判题流程全文：`try_kernel` 硬门槛、`failure_stage` 五分类、`--device-iterations` 默认 10、失败反馈回灌 wiki。 |
| `prompts/ascendc_new_model_*.py`（6 个算子） | AscendC kernel 生成的 few-shot prompt 模板（含项目 JSON/host tiling/kernel 六段结构）。 |
| `prompts/progress_template.md` | 每轮 `try #N` 复盘模板（做了什么/查了什么/反思），"不允许连续两轮以上都'本轮无 wiki 查询'"。 |
| `evaluation.py`、`eval_single_runner.py`、`utils/`（未全镜像） | 编译→正确性（atol/rtol 1e-4）→性能（5 correctness trial / 100 perf trial / 3 warmup）流水线。 |
| `dataset.py`、`reference/`（900+ 行/数十算子） | 任务定义与 PyTorch 参考实现。 |

## github__KuaaMU__ascend-operator-tackling（https://github.com/KuaaMU/ascend-operator-tackling）
| 文件 | 一句话 |
|---|---|
| `skills/ascend-operator-tackling/SKILL.md` | L0 五条第一性原理（证据优先、口径唯一、归因先于修改、泛化先于特例、失败要有价格）+ L1 决策框架 + L2 循环骨架。 |
| `references/profiles/ascend-cann.md` | **7 层优化顺序** + 算子专属失败家族（Floor 忽略 / Raw primitive 当完整路径 / **内容型 shortcut** / 状态污染 / 并行神话）。 |
| `references/failure-patterns.md` | 8 个通用失败家族（基线失效、摘要覆盖事实、参数扫描代替归因、特例堆积…）。 |
| `references/gates.md` | 三道二元门禁：正确性门 / 性能门（含"常见偷换"清单）/ 交付门。 |
| `references/loop.md`、`references/evidence.md`、`references/hard-set.md`、`references/multi-agent.md`、`references/efficiency.md`、`references/state-files.md`、`references/decision-priority.md`、`references/file-hygiene.md`、`references/examples.md`、`references/hard-set.md` | 自主循环、证据层级与 provenance、困难集、赛马纪律、效率复盘、状态文件、文件财政纪律。 |
| `assets/mission/*.md`、`scripts/*.py` | 任务模板（STATE/TRUTH/PLAN/CANDIDATES/HARD-SET…）与脚手架（`init_mission.py`/`mission_lint.py`/`new_candidate.py`）。 |

## github__ShwStone__Ascend-S7（https://github.com/ShwStone/Ascend-S7）
| 文件 | 一句话 |
|---|---|
| `README.md` | S7 赛季五题前 10 的复盘：手动 double buffer（`SetFlag/WaitFlag` 手算 buffer 地址）、Fmax 广播枚举顺序、**"为了一个数读 32B 仍比标量快"**。 |
| `PdistGrad/`、`Softplus/`、`Trace/`（`op_host` + `op_kernel`） | 三个算子的完整实现（含 `Gather` 把 32B 抓成连续、`ReduceSum` 收尾）。 |

## github__ShwStone__Ascend-Champion-2（https://github.com/ShwStone/Ascend-Champion-2）
| 文件 | 一句话 |
|---|---|
| `README.md` | 第二届年度冠军（isnan 第三、erfinv 第二、总榜第一）：`CompareScalar`+`Select` 无分支、`PipeBarrier<PIPE_V>` 纪律、40 核映射 20 核降总线竞争。 |
| `Erfinv_zip/`、`IsNan_zip/` | 两题完整 op_host/op_kernel。 |

## github__sunkafei__ascend-operator-challenge-final（https://github.com/sunkafei/ascend-operator-challenge-final）
| 文件 | 一句话 |
|---|---|
| `Gcd/op_host/gcd.cpp`、`Gcd/op_kernel/gcd.cpp`、`Gcd/op_host/gcd_tiling.h` | 2024 决赛 Gcd 算子的四文件结构（与 CANNJudge 上传面同构）。 |
| `Gcd/cmake/**`、`Gcd/build.sh`、`Gcd/scripts/install.sh` | 官方算子工程骨架与构建脚本。 |
| `Case/test_op.py`、`Case/run.sh`、`Case/get_time.py` | aclnn 调用与计时例程。 |

## github__linnlh__ascendc-2024-final（https://github.com/linnlh/ascendc-2024-final）
| 文件 | 一句话 |
|---|---|
| `README.md` | 373 B，仅项目说明。 |
| `submit.sh` | 448 B，提交脚本（4 文件打包形态可对照）。 |

## github__Leon210111__10th-CICIEC-Fantawild-Ascend（https://github.com/Leon210111/10th-CICIEC-Fantawild-Ascend）
| 文件 | 一句话 |
|---|---|
| `mmhuman3d/CLAUDE.md`、`rtmpose/CLAUDE.md`、`sherpa_onnx/claude.md` | 三份 CLAUDE.md，但都是 310B（Orange Pi AIpro）推理部署的工程指令，**不含**算子开发/AI 协作协议。 |
| `rtmpose/work_flow.md`、`rtmpose/histroy_message.md`、`rtmpose/ATC_CONVERSION_GUIDE.md` | 310B 上 ONNX→OM 转换与部署流程（与本项目判分无关）。 |
"""


def w(path, text):
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return len(text)


n1 = w(os.path.join(OUT, "REPORT.md"), R)
n2 = w(os.path.join(OUT, "INDEX.md"), I)
for p in ("REPORT.md", "INDEX.md"):
    t = io.open(os.path.join(OUT, p), encoding="utf-8", newline="").read()
    bad = [(i, hex(ord(c))) for i, c in enumerate(t) if ord(c) < 0x20 and c not in "\n\t"]
    print(p, "chars=", len(t), "CR=", t.count("\r"), "ctrl=", bad[:5], "lines=", t.count("\n") + 1)
print("WROTE", n1, n2)
