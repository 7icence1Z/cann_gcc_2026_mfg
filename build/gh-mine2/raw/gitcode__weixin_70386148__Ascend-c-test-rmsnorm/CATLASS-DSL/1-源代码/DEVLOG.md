# CATLASS DSL RMSNorm 开发日志（DEVLOG）

> 算子：RMSNorm（rstd = 1/sqrt(mean(x²)+eps)）
> 语言：CATLASS DSL（TLA，Python 前端 → TLA Dialect → MLIR → AscendNPU-IR → 核函数）
> 设备：Ascend950PR_9589，CANN 9.2.0
> 横向对比评测第 7 语言（Triton 8.76 / AscendC-Basic 7.90 之后）
> 记录规范：时间戳 + 现象→定位手段→根因→解决 + 各阶段耗时

---

## 阶段 0：环境准备（AscendNPU-IR 一次性构建，单独计时维度）

### 2026-09-18 前置勘察（静态，未耗构建资源）

- **环境现状核查**：
  - conda `sunyy_catlass_dsl` ✅（py3.12.14 / clang 19.1.7 / cmake 3.31.8 / ninja 1.13.2）
  - AscendNPU-IR 外层子模块已检入 `a07821269ede7a5e683ac02c8a2d291608083741` ✅
  - 内层子模块 `third-party/llvm-project`、`third-party/triton` **空目录未初始化** ❌
  - `build/` 不存在 → AscendNPU-IR 未构建 ❌
  - 资源：56 核 / 314GB 内存（可用 170GB）/ 磁盘可用 3.1TB
- **API 能力静态核查结论**（详见规划汇报）：
  - rstd 输出 ✅ / bf16·fp16·fp32 ✅ / fp32 cast 累加 ✅ / reduce(ADD) ✅ / 多核 block_idx ✅ / 4D host-flatten ✅
  - rsqrt：无直接 API，备选 `exp(-0.5·log(x))`（同 950 impl 链路）或 `1/sqrt`
  - **最大风险**：非 32B 对齐尾块（V3:8193f32/S4:4097/S9:255/S10:8193bf16）——`tla.copy` DMA 要求主导维 32B 对齐，文档指路"物理 layout 放大"或"寄存器 UnalignLoad/Store"，需微实验定夺
- **参考范式**：`rmsnorm_3510_impl.h` = ComputeSum(fp32 累加) → LocalMemBar → ComputeY(BRC 广播 rstd + ln/muls/exp + ×γ)；DSL 骨架 = `reduction_ops.py` + `basic_vadd.py`（动态 shape）+ `load_store_mask.py` + `cast_multi.py`
- **决策（已与负责人确认）**：本机直建（方案 A）；编译策略"先动态 shape 单产物跑通精度，V5 性能口径再做静态特化对比"
- 耗时：静态勘察 ~15min

### 构建计时记录

| 阶段 | 开始 | 结束 | 耗时 |
|---|---|---|---|
| submodule 源码就绪（llvm 9c0841dc + triton c3c476f） | 12:54 | 13:09 | ~15min（含 #1/#2/#3 排障） |
| AscendNPU-IR build.sh -j 56 | 13:10 | 13:31:52 | **21min**（ccache 命中率高，远低于 SOP 估的 30min~1h） |
| tla_dsl ./build.sh（含 editable 安装） | 13:32 | 13:36:25 | ~4min |
| 产物校验 6 项 + import tla + 官方样例上板 | 13:36 | 13:37 | 1min |
| torch 2.9.0+cpu / torch-npu 2.9.0.post6 安装 | 13:22 | 13:24 | ~2min（并行于构建；补装 PyYAML/ml_dtypes 解依赖错误） |
| 微实验（exp1–exp8, 6 个脚本） | 13:37 | 14:00 | ~23min |
| kernel v1→v5 迭代 + 全量排障 | 13:40 | 14:35 | ~55min |
| **精度测试 16/16 PASS** | 14:35 | 14:40 | 5min |

### 环境总结
AscendNPU-IR + DSL 工具链端到端构建 **~40 分钟**（SOP 估 30min~1h，实测靠 ccache 加速）。torch 运行时需另装（构建环境默认不含）。

---

## 阶段 1：kernel 开发排障记录（v1→v5，全部现象→定位→根因→解决）

### 微实验结论（上板实证，写进体验报告的核心素材）

| 实验 | 结论 |
|---|---|
| exp1 | **非 32B 对齐 (1,N) 动态 tile copy 原生支持**（f32 8193/bf16 8193/f16 4097 多行精确往返）——文档"优先 32B 对齐"只是性能建议，非功能限制 |
| exp2a | widen cast slot0/1 = **even/odd 位置交错拆分**（128 lane bf16 → 各 64 lane f32） |
| exp2b | narrow cast：f32 64 lane → slot0 落 bf16 寄存器 even 位、slot1 落 odd 位 |
| exp2c | `tla.interleave` 作用于**物理 lane**——对 sparse 槽位向量交插得到错位结果（不可用于窄化合并） |
| exp2d | **narrow(e/o) → bitwise_or → store = 正确合并路径**（唯一差异是 CAST_ROUND 与 RNE 在精确 .5 值的平局舍入，1ulp，真实数据无影响） |
| exp3 | `update_mask(true_shape ≥ lane 数)` **钳位为 ALL**——尾块处理可单循环免运行期分支 |
| exp4 | BRC_B32 广播 + exp(-0.5·log(x)) rsqrt 链路与 1/sqrt **逐位一致（relerr=0）** |
| exp5 | 4B/2B 小拷贝单次 PASS；循环内复用单 buffer 小拷贝失败（跨迭代 MTE 竞态，见 #7） |
| exp6 | MTE3(UB→GM) 非对齐尺寸（2B~16KB 全档）**全部 PASS 且确定性**——非对齐写回不是瓶颈 |
| exp8 | 单 buffer 段循环 flag 纪律（wait yflush→store→set/wait done→copy→set yflush）**5/5 确定性通过**——flag 原语本身可靠 |

### 问题 #5：VectorSSA 单寄存器宽度限制（13:38）
- 现象：`VectorSSA valid_lanes must be <= 128 for bf16, got 8192`
- 根因：**VectorSSA ≤ 1 物理寄存器（256B）**——CHUNK=4096 元素整块 load/cast 非法；文档未显式写明
- 解决：计算粒度改为物理寄存器段（2B dtype 128 lane / f32 64 lane），DMA 粒度（行拷贝）与计算粒度解耦

### 问题 #6：动态 for/if 的名字提升限制（13:52–13:55）
- 现象1：`dynamic Tla for values used after the loop must be initialized before the loop`（尾段块复用循环内变量名）
- 现象2：`dynamic Tla if requires variables used after the branch...`（dtype 分支变量 yv）
- 现象3：`if is_float32:` 被判动态 if，死分支（f32 与 bf16 混合 dtype 乘法）在追踪期报错
- 解决：变量按块前缀隔离（a_/b_/t_）；**dtype 分支拆成两个 kernel 函数**（工厂分发）

### 问题 #7：跨迭代/跨段 MTE 竞态（非确定性数据错乱）（13:56–14:09）
- 现象：f32 对齐场景偶发 cos≈0.5（全部偶数段错）、(2,129) 非确定 garbage
- 定位：错误元素位置图谱（按 64-lane 段聚合）显示严格周期性 → y_ub 单 buffer"VECTOR 写下一段 vs MTE3 读上一段"竞态；bf16 计算长（4 cast+or）掩盖、f32 计算短暴露
- 解决：MTE3→VECTOR 方向 `yflush` flag（预置位 + 段前 wait 段后 set，全直线）
- 附加发现：v3 尝试 flash_attention 式 `_0/_1` 奇偶双缓冲 flag——**scf.if 内的 set/wait flag 会被执行降低层提升为无条件双执行**（MLIR 层 scf.if 正确、执行层失效）→ 一律直线化；官方 flash 样例的奇偶 if 应是编译期展开路径，运行期 scf.if 包 flag 不可用

### 问题 #8：tile_view coord 是 tile 网格索引 ≠ 元素偏移（14:10–14:20）
- 现象：(3,257) 每行恰好 2 元素错、值对调（y[4]↔y[256]）；(127,255) **设备崩溃 507035**
- 定位：错误值溯源（y[4] 的值 = y[256] 的期望值）→ 尾段 tile `(1, t_rem)@(r, n_seg-1)` 的 col 坐标按 tile 宽 t_rem 计网格 → 实际落在元素偏移 4 而非 256；rstd 批量拷贝 `(my_rows,)@(row_begin)` 同病（M=127 时覆盖 [4b,4b+2) 越界写 → 崩溃）
- 解决（v5）：**y 宿主侧垫宽到 seg 倍数**（垫层写无害，末段 tile 天然覆盖行尾+垫层，尾段拷贝分支整体消失）；**rstd 改逐行 1 元素 tile 拷贝**（tile 宽 1 → 网格索引恒等于行号）
- 教训：**tile_view 的 coord 语义 = floor(元素偏移 / tile 尺寸)**，tile 尺寸非整除偏移时不可用；文档未强调

### 问题 #9：ptr 算术 + 运行期乘积偏移错位（14:25–14:30）
- 现象：`mem_y.ptr + r*n + s*seg`（flash_attention 同款写法）在动态 GM tensor 上偏移错乱（row1 读到 row2 数据）；另一形态报 4D memref 类型错配
- 根因：ptr 算术对动态 layout tensor 的偏移表达式支持不完整（官方样例仅运行期×编译期常量场景）
- 解决：弃用，回到 tile_view + 垫宽方案

### 问题 #10：设备故障态与自恢复（14:30）
- 现象：崩溃后新进程报 507033/E39007 `Subprocess_Startup_Timeout`，无法初始化设备
- 定位：崩溃把设备打入故障态；故障进程退出后**约数分钟自愈**；期间可用 `ASCEND_RT_VISIBLE_DEVICES=1` 切 1 卡继续
- 教训：写实调试 kernel 前先确认进程退出干净；双卡机器留一张健康卡兜底

### v5 最终结构（16/16 PASS 的版本）
```
行连续分块 (rpb=ceil(M/nb), 尾块/空块钳 0)
└─ per block: gamma 常驻 → per row:
   ├─ x 行拷贝 (1,N) MTE2 [非对齐原生支持]
   ├─ Pass A [vec.func]: 尾段 bitwise_not(update_mask) 清零 → 段循环 widen(e/o)·f32 平方
   │   寄存器累加 → reduce → BRC_B32 广播 → exp(-0.5·log) → rstd 槽
   ├─ rstd 逐行 1 元素拷贝 (1,)@(r)
   └─ Pass B: 段循环 [wait yflush → widen(e/o)·f32 乘 → narrow(e/o) → or 合并
       → store → set/wait done → (1,seg) tile 拷贝回垫宽 y → set yflush]
   行尾 pipe_barrier(ALL)（x_ub 跨行复用保护）
```


### 问题 #3：gitcode 大对象 SHA 直取中途断流，git 永不重试（2026-09-18 13:02–13:05）

- **现象**：llvm 全量 fetch 的 tmp_pack 停在 1.4GB（13:02 后零增长），进程 `/proc/io` rchar 15s 仅增 18KB；TCP 已死但 git 不退出。
- **定位手段**：对比 pack 文件 mtime + `/proc/<pid>/io` 两次采样确认零流量；读全局 gitconfig 发现 `lowSpeedLimit=0, lowSpeedTime=999999`（人为配置为永不超时）。
- **根因**：gitcode 服务端对大流量单连接中途断开（~1.4GB 处），git 客户端低速阈值被禁用后无限等待。
- **解决**：kill 后改用 `--depth 1 <SHA>` 浅取（单快照 235MB vs 全历史 1.4GB+），写成带 `timeout 1500` + 重试 8 次的脚本 `/tmp/opencode/fetch_shallow.sh`，一次成功。triton 同样浅取（gitcode 官方同步镜像 gitcode.com/triton-lang/triton.git 实测可 SHA 直取）。
- **教训**：国内镜像大仓克隆优先 `--depth 1 <pin-SHA>`（gitcode 支持 SHA-in-want 浅取）；全量 fetch 在禁用低速超时的 gitconfig 下会把断连伪装成"卡死"。

### 问题 #4：手工准备的 triton 子模块 gitdir HEAD 悬空（2026-09-18 13:06–13:08）

- **现象**：`git submodule update` 对 triton 报 `Needed a single revision / Unable to find current revision`，工作区为空。
- **定位手段**：`git -C triton rev-parse HEAD` 失败 → 裸 gitdir 的 HEAD 指向不存在的默认分支，fetch 只写了 FETCH_HEAD。
- **解决**：`update-ref refs/heads/_pin <SHA>` + `symbolic-ref HEAD refs/heads/_pin` → 重跑 submodule update（此时 HEAD 已等于 pin，update 判定无需动作）→ 工作区仍空 → `git checkout -f HEAD` 强制检出成功（23MB 源码树）。
- **教训**：手工注入子模块 gitdir 时，fetch 之后必须把 SHA 挂到可达引用并设好 HEAD，否则 submodule update 的"当前版本"探测必然失败。

### 设计决策记录（静态研究结论，2026-09-18 13:00–13:20）

- **kernel 结构**：行并行（block 步长循环）+ gamma/x 行常驻 UB + 两趟（Sum→Y）分 chunk；对齐 `rmsnorm_3510_impl.h` 范式（BRC_B32 广播、fp32 中间域、LocalMemBar 位置）
- **rsqrt 实现**：`exp(-0.5·log(x))`（与 950 impl 的 ln+muls+exp 链一致），备选 1/sqrt 视精度
- **cast 槽位**：窄化/宽化 RegSlot 配对用 ZERO（even），依据官方 cast_multi 样例注释"must match the narrow's part_odd"
- **动态 shape**：`mark_layout_dynamic` + `make_shape(运行期值)`（测试 test_frontend_lowering.py:422 实证支持）→ 每 dtype 单编译产物覆盖全部用例
- **尾块**：全 chunk 视图 + `update_mask(n_tail)` + 运行期 `if`（官方 lazy_conditions/control_flow 文档实证）；写回 chunk 粒度动态 (1, n_tail) tile，避免越界写
- **UB 预算**（静态分配，最坏 dtype）：bf16 x88K+γ88K+acc16K+y8K+rstd16K=216K < 256K ✓
- **rstd 标量通路**：reduce→1 元素槽→BRC_B32 广播（避免 1-lane 向量算术语义不确定）；输出走 lane0→(1,) tile→4B 小拷贝（官方 reduction_ops 2 元素小拷贝先例）
- **待上板微实验**：① 非 32B 对齐行拷贝（V3/S4/S9/S10 的 (1,N) 动态 tile copy 是否原生支持 pad）；② cast 槽位数值正确性（gamma=1/x=arange 受控 case）；③ update_mask(true_shape ≥ lane 数) 是否钳位为 ALL（可简化循环结构）

### 问题 #1：github.com 不可达导致 submodule 初始化停滞（2026-09-18 12:54–13:01）

- **现象**：`git submodule update --init --recursive` 卡死在 `Cloning into .../triton`，进程 io rchar 仅 14KB，20min 无进展；`curl -sI https://github.com` 无响应、`git ls-remote github.com` 超时。
- **定位手段**：读 `/proc/<pid>/io` 确认零流量 → `cat .gitmodules` 发现 triton 指向 github、llvm-project 指向 gitcode（华为镜像）→ 逐一 `git ls-remote` 探测各镜像可达性。
- **根因**：本机网络到 github.com 不通（triton-lang/triton 官方源不可达）；且首次尝试 `git submodule update --init --recursive` 的完整命令把 triton（github）排在前面，堵死了后续所有子模块。
- **解决**：
  1. kill 停滞进程，改为按子模块逐个初始化（先 llvm 后 triton）
  2. llvm-project：原生 gitcode URL 直取 pin SHA `9c0841dc`（该仓库无 HEAD ref，git 自动回退 SHA 直取，可用）
  3. triton：发现 gitcode 有官方同步镜像 `gitcode.com/triton-lang/triton.git`，实测 `git fetch --depth 1 origin c3c476f3`（pin SHA）成功 → `git config submodule.third-party/triton.url` 本地覆盖 URL
  - **教训**：子模块混用多源时必须先审视 `.gitmodules` 的每个 URL 可达性再跑 `--recursive`；华为内网/科研网环境优先 gitcode 同名镜像。

### 问题 #2：失效 `.git` 指针文件导致 llvm 子模块克隆被跳过（2026-09-18 13:01）

- **现象**：`git submodule update --init third-party/llvm-project` 秒退，报 `fatal: Needed a single revision / Unable to find current revision`，未发生任何网络传输。
- **定位手段**：`ls -la third-party/llvm-project/` 发现仅有一个 9月4日残留的 `.git` 指针文件，指向 `catlass/.git/modules/.../AscendNPU-IR/modules/third-party/llvm-project`（不存在）。
- **根因**：仓库初始检入（9月4日）时有过一次失败的子模块初始化，留下悬空 `.git` 文件；git 误判"已有 gitdir"跳过 clone 阶段，直接进 update 阶段解析 HEAD 失败。
- **解决**：`rm third-party/llvm-project/.git` 后重跑 `git submodule update --init third-party/llvm-project`，克隆正常启动（SHA 直取）。
- **教训**：`Unable to find current revision` + 日志中无 `Cloning into` = 子模块目录有残留 gitdir 指针，先清理再初始化。



---

## 阶段 2：性能优化记录（v6→v8，2026-09-18 14:40–16:10）

### 性能演进（V5 = 8192×4096 bf16，msprof Task Duration，builtin=51.0us）

| 版本 | 结构 | V5 耗时 | 相对 builtin | 关键改动 |
|---|---|---|---|---|
| v5 | 段模式（每段 flag 循环 + 逐段 256B MTE3 + 逐行 barrier） | 806.9us | 6.3% | 正确性基线 |
| v6 | 行模式（y 行常驻单拷贝/行 + xfree flag 代 barrier） | 119.2us | 42.9% | 消除逐段拷贝与 barrier |
| v7 | + constexpr 段分块展开（32/块） | 119.2→66* | ~77%* | 消除动态段循环每迭代 ~300-600ns 物化开销 |
| v8 | + 成对展开双缓冲（MTE2 预取/VECTOR 计算重叠，flag 对 _0/_1 文本级展开） | **66.2us** | **77.0%** | 流水线化 |
| v8' | + 单块直通（n_seg≤64 免 acc-tile 往返）/ rstd 拷贝合并 | 66.2us | 77.0% | 无增益（非瓶颈） |
| V4 (1×22528) | v8 分块版 | **7.86us** | 61.2%（builtin 4.81us） | — |

*中间反复：v7 全展开 176 段触发 bisheng 编译失败 → 分块；单块版误用动态布局视图（x_ub 继承 mark_layout_dynamic）比静态视图慢 3.7×（249us）→ 一律静态 2D 视图。

### 最终瓶颈证据（msprof PipeUtilization，V5）
- aiv_vec_ratio = **0.85**（向量管饱和——行式结构的算子数极限）
- aiv_mte2_ratio = 0.92，aiv_scalar_ratio = 0.29，mte3 = 0.47
- 每行 ~672 向量 op（Pass A 32×7 + Pass B 32×14）× 128 行/64 block 并行 → ~45-56us 纯向量时间
- **结构性天花板**：950 官方范式（rmsnorm_3510_impl.h）用 Reg API 垂直累加（lane=行，LoadDataWithT 转置装载）把 64 行的同列元素放进一个寄存器同时累加——**DSL 的 load 只有 RowMajor 连续语义（LoadDist: NORM/BRC/DINTLV/US_B8，无转置）**，垂直范式不可表达。行式结构下 vec_ratio 0.85 已近极限，77% 为当前 DSL 装载模型的结构性上限附近。

### 问题 #11：动态循环每迭代 ~300-600ns 固定开销（exp7 实证）
- 纯寄存器 FMA 循环 176 迭代 = 208.5us（1.2us/迭代）——scf.for 的 VectorSSA iter_arg 每迭代经 UB 物化
- 段循环（load/mul/store）= 356ns/迭代
- 对策：constexpr 分块展开（32/块）+ 块间经 UB acc-tile 累加（免跨块寄存器携带）

### 问题 #12：coord/ptr 算术表达式缺陷族（exp6/8/9 实证）
- `coord = c*32+s`（运行期×常量）→ 静默错位（数据 garbage/崩溃）
- `ptr + r*n + s*seg`（运行期×运行期）→ 偏移错乱 / 4D memref 类型错配
- **(1,)@(c) 动态坐标 1 元素 store → 设备崩溃 507035**（多块场景元凶；换 64-lane acc-tile load-add-store + local_mem_bar 后修复）
- 规避规则：**coord 只用"单个循环变量或纯常量"；跨行寻址只用加法（row_begin+j+j）；小元素写走宽 tile + 掩码**

### 问题 #13：环境事件——共享机器 CANN 符号链接被外部改动（14:56）
- 现象：torch_npu 突然报 libhccl.so 缺失；`/usr/local/Ascend/ascend-toolkit/latest` 被改为指向新装的另一套 `/usr/local/Ascend/cann`
- 解决：所有脚本改用 `/usr/local/Ascend/cann-9.2.0/set_env.sh` 直连
- 教训：共享机器上版本化绝对路径比符号链接可靠；跑长任务前快照关键环境

### 最终交付状态
- **精度**：V1–V6 6/6 + S1–S10 10/10 = **16/16 PASS**（免调优直跑，v8 代码）
- **性能**：V5 = 66.22us（BW 2027GB/s 含 L2 命中）vs builtin 51.00us → **77.01% < 95% 未达标**；V4 = 7.86us vs 4.81us → 61.19%（对照项）
- 配对采集：PERF_REPS=5 同会话，各组中位数稳定（V5: 66.0-66.5；V4: 7.77-7.91）

---

## 阶段 3：达标冲刺（2026-09-18 16:45–17:30，应"还能调优吗"）

### 问题 #14：Pass B 的 fp32 中间域是算子大头 → bf16 原生乘（16:45–17:00）
- 分析：每行 672 向量算子中 Pass B 占 448，其中 7/14 是 cast/or 开销；AVE 支持 bf16×bf16 向量乘（masked_binary 实证），误差预算 ~0.6% 最坏 vs V5 容差 0.2+ → 可行
- rstd 稠密 bf16 广播构造：`or(narrow(E), narrow(O))` = 3 算子/行（exp2b/2d 已证空位为 0）——绕开 exp2e 发现的 bf16 BRC 稀疏坑
- 中间尝试：Pass A 原生平方（sq 在 bf16 域）→ rstd 误差 1.4e-4 恰好超 1e-4 容差（bf16 平方 0.4%/元素求和残留）→ **回退 Pass A 到 fp32 widen**（rstd 回 1e-7），只保留 Pass B 原生
- 结果：V5 66.2 → **64.5us（79.1%）**；精度 16 用例全过（y 误差 0.03-0.06 vs 容差 0.16+）

### 问题 #15：MTE2 突发大小敏感性实验（exp10，17:00–17:15）
- 单 AIV 1MB 往返（flag 全串行）：8KB 突发 12.3GB/s → 16KB 13.7 → 32KB 16.4 → 64KB 16.0（**平台 ~16GB/s**）
- 真实 kernel 的 MTE2 有效带宽 16.8GB/s（PipeUtilization 实测，双缓冲流水保持 0.92 busy）——**已处于平台顶**
- 踩坑记录：实验两次崩溃（coord 乘法表达式 + tile 高 2 时坐标=块索引非行号——同一 coord 语义雷的两变体）

### 达标判定与最终归因（17:15–17:30）
- builtin 同为 64 blocks、同总量 x 64MB：51.39us → 每核有效 ~19.5GB/s；DSL 拷贝通路 16.8GB/s（**-14%**）
- **剩余 15.5% 差距 = DSL DMA 通路带宽差（16.8 vs 19.5 GB/s/核）**，属工具链层（DSL→HIVM 的 DMA 配置），kernel 侧无手段
- 垂直范式（builtin 降算子数+优 DMA 模式的根本手段）被"无转置装载"阻断
- **结论：95% 在当前工具链不可达；80.53% 为 row-wise 结构 + DSL 拷贝通路下的实测上限**

### 最终成绩（PERF_REPS=5 正式口径）
| 项 | CATLASS | builtin | 比值 | 判定 |
|---|---|---|---|---|
| V5 (8192×4096 bf16) | 63.81us | 51.39us | **80.53%** | ❌ 未达 95% |
| V4 (1×22528 bf16) | 7.52us | 4.86us | 64.55% | 对照记录 |
| 精度 V1–V6+S1–S10 | 16/16 | — | — | ✅ |
