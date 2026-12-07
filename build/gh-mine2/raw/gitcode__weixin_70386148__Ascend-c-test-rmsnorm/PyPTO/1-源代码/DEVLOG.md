# RMSNorm × PyPTO 开发日志（DEVLOG）

> 评测：Ascend950 算子编程语言横向对比（第 3 语言：PyPTO）
> 设备：Ascend950PR_9589 ｜ CANN 9.2.0 ｜ conda 环境：sunyy_pypto（torch 2.12.0+cpu / torch-npu 2.12.0 / pypto 0.2.1）
> 记录规范：时间戳 + 每个问题按「现象→定位手段→根因→解决」记录 + 各阶段耗时

---

## 0. 环境与规划

### 2026-09-16 09:30~09:55 规划侦察（~25min）

- 环境验证：`source set_env.sh && sunyy_pypto python test_pypto.py` → `PYPTO ENV READY`，NPU compute test: True（2 卡）
- 评测方案 docx 精读：算子定义 rstd=1/sqrt(mean(x²)+eps)、V1–V6 + S1–S10、容差（fp32 1e-4/0.99999、fp16 1e-3/0.9999、bf16 2e-2/0.999）、rstd 单独比对 fp32 1e-4、性能 msprof op Task Duration、V5 ≥ BuiltIn 95%
- 测试协议复用：gen_data.py / golden.py 逐字复用 AscendC-Basic 轮；test_precision.py / test_performance.py 照抄 Triton 轮（Python runner 模式）
- **API 能力核查**（.devkit 文档 + gym 样例 + 安装包源码三方对照）：
  - 高阶 `pypto.rms_norm` 只返回 y、无 rstd → 必须手写 tile 实现（与 AscendC 轮"不调用高阶"同口径）
  - cast 支持 fp16/bf16/fp32 互转，默认舍入与 torch 对齐 → fp32 域计算方案成立
  - `pypto.view(..., valid_shape=...)` 支持行/列尾块动态掩蔽（SymbolicScalar）→ V3 非对齐、行尾块有解
  - `pypto.sum(t, -1, keepdim=True)` + 二元算子广播 [M,1]×[M,N]（phi_3 样例实证）→ rstd 计算与广播成立
  - gym kda_chunk_impl.py 实证：动态 `pypto.loop` 内 loop-carried tile 变量 + `pypto.cond(pypto.is_loop_end(...))` → 大 N 两趟列切分成立
  - `pypto.loop` 默认展开并多核分发（官方 loops.md）；M=1 时行循环仅 1 迭代 → 单核（与 AscendC 轮同局限）
  - **版本差异发现**：pypto-pro-op-kb 的验证样例 norm_softmax_rms_l2_impl.py 用 `pl.row_sum/pl.row_expand_*`，但安装的 pypto_pro 0.2.1 实际 API 是 `pl.sum(out,src,tmp,dim)/pl.expand_mul(...)`——KB 样例针对更新版本编写，若走 Pro 路线需适配
- **参考实现**：主路径骨架 = gym `phi_3_mini_4k_instruct/rms_norm/rms_norm_impl.py`（手写 tile RMSNorm，TILE_M=4）；大 N 骨架 = gym `kimi_linear_48b_a3b/kda/kda_chunk_impl.py`
- **决策（已与用户确认）**：① Tensor 方式优先、Pro 兜底；② 双路径（主路径 + 大 N 列切分）；③ builtin 基线沿用 sunyy_triton 环境锚点（与 Triton/AscendC 轮同源，比值可比）
- 性能基线参考：V5 builtin ≈ 54.3us（AscendC 轮 101.02%、Triton 轮 97.14%）→ pypto 需 ≤ ~57us

### 设计要点（规划产出）

```
主路径（N ≤ fp32 tile 64KB 上限，即 N ≤ 16384/TILE_M）:
    行循环（多核分发）→ view(valid_shape=行尾) → cast fp32 → x² → sum(-1) → *1/N+eps → rsqrt
    → mul rstd（广播）→ mul gamma（广播 [1,N]）→ cast 回原 dtype → assemble y + assemble rstd
大 N 路径（V4: 22528 / S7: 45056）:
    行循环 → pass1 列块循环累加 sumsq（loop-carried acc）→ rstd → assemble rstd
    → pass2 列块循环：cast → mul rstd → mul gamma 块 → cast → assemble
host wrapper：任意 rank 展平 2D（M×N），rstd 输出 fp32 [M]（reshape 回 x.shape[:-1]）
kernel 缓存：按 (path, N, dtype, TILE_M) 静态特化 JIT；M 为 DYNAMIC 不触发重编
```

---

## 1. 环境阻塞：pypto wheel 头文件与 CANN 指令集失配（P0）

### 2026-09-16 09:55~10:05（定位+修复 ~10min）

- **现象**：首个 smoke case（8×64 fp32）JIT 编译即失败：
  `PyptoGeneralError: Failed to compile function '_rmsnorm_main'. ErrCode: F63001, kernel compilation failed, ret = 512`
  （SOP 的 `PYPTO ENV READY` 只验证了 import + torch_npu 基本计算，**从未编译过任何 tile kernel**——环境就绪标志不充分）
- **定位手段**：
  1. pypto 编译产物留在 `./output/output_*/kernel_aicore/`，手动重跑其中的 `make -f Makefile_*.compile`（需在 rmsnorm 工作目录下执行）拿到真实编译错误
  2. 错误指向 `pypto/lib/include/tileop/vector/unary/transcendental.h:289: no member named 'TMULA' in namespace 'pto'`
- **根因**：CANN 9.2.0 自带的 pypto 0.2.1 wheel（`cann-9.2.0/x86_64-linux/lib64/pypto-0.2.1-*.whl`）内 `transcendental.h` 的 exp 实现调用 `pto::TMULA(dst,s0,s1)`（dst += s0*s1），但 CANN 9.2.0 的 pto 指令集（`include/pto/common/pto_instr.hpp`）中该指令实名 `TMULADDDST`（映射 `TMulAddDst.hpp` 的 vmla，语义一致）——**wheel 是按更新版 CANN 头文件构建的，与随附 CANN 9.2.0 头文件内部失配**（unzip wheel 验证：源头就是 wheel 自带，非 pip 安装损坏）。任何触发该头文件实例化的 kernel（含 exp/log/transcendental 链）都会编译失败
- **解决**：最小补丁——`sed 's/pto::TMULA(/pto::TMULADDDST(/g'`（2 处），备份 `transcendental.h.tmula_bak`
  ```
  文件: /root/miniconda3/envs/sunyy_pypto/lib/python3.12/site-packages/pypto/lib/include/tileop/vector/unary/transcendental.h
  ```
- **附带发现**（不改，仅记录）：该文件此前已被打过一次补丁（存在 `.orig` 备份，内容为 constexpr 重构等美化改动）；CANN site-packages 下有 py3.14/py3.8 的 .pyc 缓存目录（`/usr/local/Ascend/cann-9.2.0/python/site-packages/pypto/`），与 conda py3.12 环境并存，import 实际解析到 conda 侧完整包（CANN 侧无 `__init__.py`，是残缺缓存目录，不构成包）

### 2026-09-16 10:05~11:10 主路径/大N路径打通（~65min，含下述问题）

- 补丁后 smoke 顺序结果：
  - 主路径 (8,64) fp32 → y_atol 2.4e-7 ✓；(3,4096)/(1,4096) bf16 → **y_atol=0.00**、rstd 1.19e-7 ✓
  - M 变化不触发重编（(3,4096) 编译 21.8s，(1,4096) 复用缓存 1.2s）——DYNAMIC M 生效
- **问题2：大N路径（V4）编译超慢**
  - 现象：pass2（LOOP_C_SCALE）编译 >10min 不返回，make 子进程被外层 timeout 终止
  - 定位手段：`pypto.set_host_options(compile_monitor_enable=2)` 打印 pass 进度 → InsertSync pass 156s（阈值 2.46s）、CodegenPreproc 31s；查产物：pass2 的 cpp **6.6MB / 24600 ops**
  - 根因分析：24600 ≈ 8192×3（chunk×迭代数）——**每迭代恰好 1 个 tile op 被逐元素标量化**。pass2 中唯一逐元素嫌疑是 `mul(x_f [1,chunk], rstd_t [1,1])` 的 [1,1] 广播（主路径 [TILE_M,1]×[TILE_M,N] 广播生成 cpp 仅 81 行，正常向量化）→ 结论：**[1,1]×[1,N] 广播触发标量化，[M,1]×[M,N] 不触发**（BRC 硬件广播按行生效，退化 [1,1] 无行可展）
  - 解决：① 大N路径 TILE_M 1→2（广播变 [2,1]，与主路径同模式）；② gamma 改为 [1,n] 二维入参（host `gamma.view(1,n)`），pass2 直接 2D view 免去 `reshape(view(gamma,[chunk]),[1,chunk])`（1D→2D reshape 亦为嫌疑对象，一并消除）
  - 效果：(1,22528) bf16（V4）编译 14.1s、y_atol=0.00 ✓；(1,45056)（S7）13.1s 全对 ✓；(3,30000) fp16 多行大N泛化 y_atol 9.8e-4（fp16 容差内）✓
- **经验沉淀（PyPTO Tensor 版）**：广播维度退化到 [1,1] 会引发编译器标量化爆炸（6.6MB cpp / InsertSync 数分钟）；写法约束：广播侧至少保留 tile_m>1 行。类似 AscendC 轮"masked Add 清零 dst"的语义陷阱，属语言级暗坑，文档未提

---

## 2. 精度测试：16/16 一次通过（2026-09-16 11:10~11:40，~30min 含 16 次 JIT 编译）

- `test_precision.py --spot`（与 Triton/AscendC 轮逐字同口径：容差+余弦+rstd 单独比对）：
  **V1–V6 6/6 PASS + S1–S10 10/10 PASS，零调试迭代**
- 覆盖边界全部通过：N=1（S3）、双奇数（S9）、4D+质数 N（S6）、bf16 非对齐大 N（S10）、
  M=1 超大 N（V4/S7）、含全零行除零保护（V6）、U(10,1000) fp32 累加（V2）
- 各用例 JIT 编译 10~25s（按 N/dtype 特化 16 个 kernel）；M 维 DYNAMIC 复用已编译 kernel
- 对比：AscendC 轮精度调试多轮（掩码/对齐/同步问题），PyPTO Tensor 轮零调试——
  抽象层级越高精度陷阱越少（唯一的坑是 [1,1] 广播标量化，属编译期问题而非数值问题）

---

## 3. 性能阶段（2026-09-16 11:40~13:30）

### 3.1 测量方法重大发现：msprof op 对 pypto kernel 不可见（P0 协议问题）

- **现象**：msprof op 不带 `--kernel-name` 时只自动采集首个 kernel（torch.randn 的 StatelessNormal）；
  显式 `--kernel-name=PYPTO__rmsnorm_main` 及 `*PYPTO*`/`*rmsnorm*`/`PYPTO*` 三种通配符全部返回
  "No profiling data matched ... All kernels were filtered out"
- **根因**：pypto 的 kernel launch 走私有 runtime（libtile_fwk），绕过 msprof op 的 LD_PRELOAD 拦截层
  （torch_npu 算子如 StatelessNormal 可正常捕获）；torch_npu.profiler 则正常可见
- **对策**：pypto 侧改用 `torch_npu.profiler(ProfilerActivity.NPU)` 采集 kernel_details.csv 的
  Duration(us)（同为 CANN profiling 子系统的 device 侧 kernel 硬件计时）；builtin 侧维持 msprof op 不变；
  交叉验证两工具对同一 torch kernel（npu_rms_norm）的读数偏差，确保比值口径可比（见 3.4）
- 另：一次调用发射 3 个 kernel（MPMD 拆分），协议按"每次调用 = 3 个 duration 求和/或 makespan"处理并全量披露

### 3.2 Tensor 模式性能摸底与调优（未达标，收敛于 ~158us ≈ builtin 29%）

- 基线（phi_3 同构写法）：3 launches × 32 blocks，span(makespan) ~337us；PipeUtilization: **scalar 0.63** / vec 0.24 / mte2 0.09 —— 标量瓶颈
- 逐tile派发结构确认：生成的 kernel body 无行循环（单 [4,4096] tile/次），行循环被 MPMD 展开成
  root function 由 AICPU 调度器逐tile派发（`pypto.loop` 会按轴展开成不同 root function——官方 performance.md 明示）
- 调优实验矩阵（perf_exp_matrix.py，V5 同数据同种子）：

| 变体 | span(makespan) | 结论 |
|---|---|---|
| A 基线 unroll[4,2,1] | 337us | phi_3 官方样例同构写法 |
| B +vec_nbuffer 16 | 253us | 多缓冲流水有效 -25% |
| C +sched(stitch1024/sched_mode0/aicpu7) | 218us | 继续有效 |
| D/E +gamma hoist 出循环 | 317/378us | **有害**（独立 root function），弃用 |
| F/G unroll=[1] | 741/497us | 小 root function 更差，佐证官方"增大 root function"理论 |
| H unroll=[16,4]+C | **159us** | unroll 16 是甜点位 |
| J/K/L/M unroll 32/64/128 | 156~159us | unroll>16 平台期 |
| Q valid_shape_optimize=1 | 158us | 无效 |
| R/S 去 sg_set_scope | 160us | 无效 |
| N 张量级整体表达（无手写循环） | 编译报错 | **动态 shape 不允许直接做 op 操作数**，必须 view+loop（DYNAMIC_SHAPE_COMPUTE_UNSUPPORTED）——Tensor 模式硬约束 |
| parallel=True + parallelism=8 | 2743us | 恶化 10x，弃用 |

- 最优（K: sched+nbuf+unroll[64,16,4], TILE_M=4）流水：vec 0.57 / scalar 0.29 / mte2 0.19 / mte3 0.10，
  32 blocks，3 launches [~118, ~130, ~35]us
- **平台期根因分析**：① 每中间量物化为独立 64KB UB tile（cast/mul/sum 各一趟 UB 读写，无寄存器垂直融合穿透），
  向量趟数约为 AscendC 寄存器式的 2 倍；② 派发粒度受 MPMD 限制（32 blocks vs AscendC 64 blocks）；
  ③ 每tile同步开销（set_flag/wait_flag ×6/块）摊不干净
- 对照 KB 实测（pypto-pro-op-kb，同算子 a5 验证）：vec util 0.91、GM 3.74TB/s —— Pro 方式（显式 SPMD）无上述三条限制
- **结论**：Tensor 模式 V5 ≈ 158us vs builtin ≈ 54us（29%），距 95% 达标线结构性地不可达。
  按既定决策切换 PyPTO Pro（pl.jit 显式 SPMD）作为性能路径；Tensor 版本保留作横向对比素材（体验报告核心章节）

---

## 4. Pro（SPMD）路径开发（2026-09-16 14:30~17:00）

### 4.1 P0：TR=2 编译失败——DN/行主序 tile 的 32B 对齐硬约束（~15min）

- **现象**：首版 TR=2 主路径 bisheng 编译失败：`pto_tile.hpp:1531 static_assert`
  —— `rd`[TR,1] DN（生成 ColMajor）与 `rdm`[1,TR] tile 均要求紧凑维 ×4B % 32 == 0，TR=2 → 8B 不满足
- **定位**：读错误信息中的 static_assert 条件 + 对照 KB 样例（其 TR=8、redg 组两块 DN tile 间距 0x400、
  rd/rdm make_tile 带 size=512 的宽裕分配）——**TR 必须为 8 的倍数**
- **解决**：TR=8；主路径 tile 列数同时做 32B 对齐 padding（n_pad = ceil32B/es，valid_shape 掩蔽真实 n，
  覆盖 S3: N=1 / S9: N=255）
- **经验**：pypto_pro 文档未提 tile shape 的 32B 对齐要求（只有 addr 对齐表），只能从 static_assert 反推

### 4.2 P0：数值全错三连环（~90min，本日最大坑，三个独立根因层层剥开）

修复 TR 后 smoke 全错（y_atol=1.6、rstd_atol=9.7e-2）。三板斧定位（受控微实验 + 生成代码审读 + pto 指令源码对照）：

**根因一：`pl.cast` 同 dtype（fp32→fp32）会做取整转换（最难找）**
- 现象：load/store 直通正确、`pl.mul` 正确（group 化后）、但主路径 rstd 呈精确的 rsqrt(j(j+1)+0.5) 模式
- 定位：微实验逐算子消融（load→mul→sum 链每步 dump 到 GM 对比），最后在"仅多一步 cast"时复现；
  直接 dump cast 输出：x=0.0156→0、x=1.5→2 —— **fp32→fp32 的 TCVT 按 RoundMode 做了取整，小数部分全丢**
- 解决：fp32 输入跳过全部同 dtype cast（直接用原 tile）；16bit↔fp32 跨 dtype cast 实测正常
- 影响：任何"保险起见加个 cast"的写法在 fp32 输入下都是静默数值炸弹；文档无任何警示

**根因二：裸 tile（非 mutex group）跨流水线无同步**
- 现象：`pl.mul(sqt, xi, xi)` 后 store(sqt) 结果为 0/1/NaN 乱值；dbg 变体每次结果不同（竞态特征）
- 定位：审读生成 kernel.cpp——mutex group 的 TLOAD/TCVT/TSTORE 均被 get_buf/rls_buf 包裹（MTE2↔V↔MTE3
  信号量同步），而 make_tile 裸 tile 的跨 pipe 使用**完全不设防**；KB 样例所有跨 pipe tile 全部在 group 内
- 解决：所有被 load/store 的 tile（含 gamma）一律 make_tile_group（单成员组亦可）；
  纯 V pipe 内的中间量/别名（sq、rd DN 别名）可裸用
- 语义笔记：a5 的 TROWSUM_IMPL 忽略 tmp 参数（文档"dim=0 不读写 tmp"对 a5 成立，a2a3 版会写）——
  tmp 传 sq 别名无害；DN(ColMajor) [TR,1] RowStride=1 稠密存储，[1,TR] 行主序别名成立（BRC_B32 广播读）

**根因三：fp32 tile 组用 sz_in 做地址间距——双缓冲互相踩踏（确定性错）**
- 现象：m=8 全过、m≥2 tile 16bit 全错（坏行固定在 tile 后半行）；fp32 全对；换分散地址的消融 kernel 全对
- 定位：fp32 对 + 地址相关 + 消融对照 → 检查地址布局：`a_f = [a0+2*sz_in, a0+3*sz_in]` 用 **sz_in（16bit
  tile 尺寸）** 做 **fp32 xfg 组**间距——xfg[0] 实际横跨 2×sz_in，与 xfg[1]/outg 重叠；fp32 时 sz_f==sz_in
  掩盖了 bug；单 tile 只用 buffer[0] 也掩盖
- 解决：每组用自己的 tile 尺寸做间距（a_f0=2*sz_in; a_out0=a_f0+2*sz_f; ...）
- 教训：UB 手工布局必须逐组核对 dtype 尺寸；16bit/fp32 混布时 sz_in≠sz_f 是隐形炸弹

修复后 Pro 路径精度 **16/16 一次通过**（V1–V6 + S1–S10，容差+余弦+rstd 三指标，test_precision.py --impl pro）。

### 4.3 环境事件记录（共享机器，全程影响）

- 16:08 设备 0 启动超时（E39007 Inner_Error_Device_Subprocess_Startup_Timeout），残留 R 状态进程已清；
  16:10 起一度改用 1 号卡（当时 0 号被占）
- **1 号卡实测比 0 号卡慢 ~10x**（torch copy 0.55 vs 1.33TB/s、builtin V5 528 vs 34us）——
  后续发现 0 号卡已恢复，全部正式测量回到 0 号卡；期间在 1 号卡上的性能数据全部作废
- 16:23:40 与 17:35+ 两个窗口，其他用户（l00276318）msprof 采集任务占用 0 号卡：期间
  builtin npu_rms_norm 528us（正常 34us）、torch copy 仅 550GB/s、KB 官方样例（标称 3.74TB/s）
  实测 0.24TB/s——整机劣化 ~10x；**同一 kernel 在轻度争抢窗口读数漂移 +20%**（74.5→92us）。
  结论：正式数据必须安静窗口采集（run_perf_battery.sh 内置竞争进程检查）

### 4.4 Pro 性能三阶段：tile 列切分 → vf 寄存器计算（2026-09-16 15:30~17:30）

**阶段一：tile 列切分路径摸底（107.8us，vec 饱和）**
- 结构：TR=8 行/tile × ch=1024 列块两趟（pass1 sumsq 累加 → rstd → pass2 重载缩放），
  blocks=64（64 块相对 32 块完美 2x 扩展，vector_core_num=64）
- V5 实测 107.8us；PipeUtilization: **vec 0.989** / mte2 0.27 / mte3 0.13 —— 向量算子饱和
- 根因：tile 算子为 UB↔UB 往返（每个 T 算子内部 vlds+vop+vsts），有效 ~7 个向量趟
  （cast/sq/reduce/cast/expand×2/cast）× UB 往返开销 ≈ builtin 寄存器垂直融合实现的 ~3 倍向量指令量
- 对照实验：KB 官方 norm_softmax_rms_l2 样例（标称 3.74TB/s）本机 0 号卡实测 17.45us/3.85TB/s ✓
  复现标称——证明模式本身可达，瓶颈在 tile 算子表达力

**阶段二：vf（Reg 计算）路径——bf16 寄存器通路全线受阻**
- 发现 pypto_pro 有 Reg 计算模式（@pl.vector_function + vf.* API，寄存器内保留计算链）
- 逐项探针实测 bf16 寄存器通路，**三个阻塞点全部实测复现**：
  1. `load_align` bf16 tile：每指令装 128 元素紧打包，`astype(layout=ZERO)` 只取偶数位元素
  2. `astype(layout=ONE)`（奇数位）**返回全零**——E/O 拆分方案死路
  3. fp32→bf16 astype 后直接 `store_align`：值落在 2 元素跨步位置（奇数位全零）——bf16 reg 无法正确写回
- 结论：**pypto_pro 0.2.1 的 bf16 数据无法在寄存器域往返**，只能在 UB 域以 tile cast 转 fp32
- vf body 语法约束：不支持 Python list/append（寄存器驻留跨循环不可行）、嵌套调用、
  无类型注解的标量参数（行循环退化为单次迭代——`: pl.DT_INT64` 注解必需）

**阶段三：fp32 域 vf 路径（74.5us，最终交付路径）**
- 结构：TRV=2 行/tile 整行驻留；xi(双缓冲)→TCVT→xf(整行 fp32 驻留)→vf pass1
  (load_align/mul/reduce_sum 逐 64 lane)→逐行 rstd 标量链→vf pass2(重载×inv×gamma 原地写回)
  →TCVT→out_bf(双缓冲)→store；**单次 GM 读**（xf 驻留复用），gamma fp32 常驻
- 首版 119us（vec 0.657，依赖链受限：每行 64 个串行 vadd 累加）
- **2 行交错优化**（TRV=2 恰好两行 → ss0/ss1 双累加链 ILP×2）→ **74.5us**（安静窗口）
- 踩坑记录（均已修复）：
  - rstd GM 映射：[TRV,8] tile 直接 store 到 [1,M] 张量行越界（只有每 tile 第 0 行落对）
    → rstd GM 按 TRV padding + 2 个静态 [1,8] 别名 group（同 mutex 8）逐行存
  - 16bit 路径漏 cast(ob, xf)（把未写过的 ob 存出去，y 为垃圾值）
- 大 N（V3/V4/S5/S6/S7 等 UB 放不下整行的）自动回落列切分路径

### 4.4b 旋钮挖掘与 TRV=4 复盘（2026-09-16 19:00~20:00，用户提示的优化角度）

**官方调优目录全量扫描**（pypto-op-perf-tune/optimization_catalog.md，S-1~S-21/F/I 全集）：
- PipelineConfig(preload)（jit 自动预取流水变换）：读 `_validate.py` 确认**强制 cube/vector
  严格交替**，纯 Vector kernel 不适用
- S-16 vf_options（LLVM 参数 vloopv2+colop-fusion）+ S-18 sg_set_tunevf_mode{0,1,2}：
  在 TRV=2 与 TRV=4 上各做同窗配对实测，**全部零效果**（75.37 vs 75.38us——vf 循环已是
  直线序列，无融合空间；这些旋钮主要面向 Tensor 前端生成的算子序列）
- S-4/S-5/S-9/S-10/S-14/S-15（合图/nbuffer/stitch/调度/Mix/ooo）：全部为 Tensor 前端
  MPMD 子图调度旋钮，Pro SPMD 单 kernel 发射不适用
- I-8 submit_before_loop：pypto.loop（Tensor）参数，pl.range 无对应

**真收获①：UB 公式 bug 平反 TRV=4**——`_vf_ub_bytes` 把双缓冲误算为 4×（应为 2×），
导致 TRV=4（实际 221.7K ≤ 预算）被错误路由到列切分路径从未测过。修正后 TRV=4
（4 行交错 ILP×4 + 每 tile 循环/存储开销减半）同窗配对实测**比 TRV=2 快 13~18%**
（vf4 72~77us vs vf2 87~93us，5 组会话一致）。

**真收获②：同进程三路交替 A/B/C 协议**——CSV kernel 名恒为 PYPTO__k（jit name 参数
不进 profiler 名），两变体按启动顺序成对解交错；mine×2 变体 + builtin 同一 profile
会话内交替，彻底免疫共享机器分钟级窗口漂移（此前跨会话读数 72↔120us 波动）。
踩坑：首个 kernel 偶发 >5ms（profiler 启动开销）若先过滤再按奇偶分配会整体错位
（abc2/abc3 结果对调的根因）——改为成对结构（对内早启动者=先发射者）后稳定。

### 4.4c 官方 pypto.rms_norm 高阶 API 实测（2026-09-16 20:20~21:00，定位 pypto 性能瓶颈归属）

背景：为区分「49% 是我们实现的问题还是 pypto 的上限」，实测官方高阶 API
（pypto/operator.py 的 rms_norm —— Tensor API 惰性组合，注意其无 rstd 输出）。
包装方式照 gym 官方样例（spatial_ssrl_3b/rms_norm/rms_norm_impl.py 的标准配方），
同进程三路配对（官方 api / 我们 Pro vf TRV=4 / builtin）。

| 实现（V5 bf16） | 口径 | 时长 | vs builtin 同窗（51~53us） |
|---|---|---|---|
| 官方 api，gym 标准配方 tile=(128,128) | 每次 3 kernel span | **616.5us** | **~8.5%** |
| 官方 api，tile 扫描最优 (1,4096) | 3 kernel span | ~388us | ~13% |
| 官方 api，(1,4096)+调度旋钮（nbuffer16+sched，来自我们 Tensor 轮矩阵） | 3 kernel span | **185.0us** | **~28%** |
| 我们手写 Tensor（当初 17 变体矩阵收敛，同 span 口径） | 3 launch span | 158us | ~29% |
| **我们手写 Pro vf TRV=4** | 单 kernel | 75~80us（本窗） | **~49% 配对** |
| builtin | 单 kernel | 51~52.9（本窗） | 100% |

结论：
1. **官方自己的实现在 V5 上只有 builtin 的 8.5%**（gym 默认配方），调优后 ~28%——
   与我们手写 Tensor 轮（29%）同级（官方 api 本质即 Tensor API 自动组合，同 MPMD 派发模型）
2. 我们的 Pro SPMD 手写（49%）**比官方 api 最优调优快 2.3~2.5 倍、比官方默认配方快 8 倍**，
   且多 rstd 输出——49% 不是实现不佳，而是 pypto 0.2.1 当前在这台 a5 上该算子的最好水平
3. gym 标准配方为 [1,31,2048] 模型 shape 调优（tile=128），直接用于大 shape 会差 3.3 倍——
   高阶 API 的自动 tiling 对 shape 敏感，无自适应

### 4.4d 深度微优化轮（2026-09-16 21:00~22:00）：UNPK 直读 + 双累加器 + 语法地雷

**探针新发现（bf16 寄存器通路补测）**：
- `vf.load_align(tile, off, dist=LoadDist.UNPK_B16)`：一次取 64 个连续 bf16 解包到偶位 →
  `astype(ZERO)` 得 64 个 fp32 —— **输入方向可用**！（此前只测了 astype ONE 失败就放弃，漏了这条路）
- 输出方向彻底无解（全部实测）：`astype(ONE)` fp32→bf16 也全零；`de_interleave(a,a)` 按模 4
  拆（非模 2）；`interleave` 是双输出拆分不是合并；`pack` 仅整型对（FP32→BF16 拒绝）
  → 输出端 TCVT tile cast 保留

**三项微优化落地**：
1. UNPK_B16 直读 bf16 xi（省 TCVT-in tile cast）：vf2 +5%，vf4 持平（保留——少一个 tile 趟）
2. 双累加器（每行奇偶 chunk 双链，ILP×8，链深 64→32）：+0~5%（收益递减，4 链时 ILP 已近饱和）
3. 标量链交错（4 行 muls/adds/sqrt/div 交错排）：随 1 落地
- 踩坑①：vf 体内常量 False 分支触发 codegen 退化（自比较 -Werror）→ 重构为按 dtype 双体
- 踩坑②：同一 tile 以不同变量名作为 vf 的 src+out 两个参数 → auto_mutex 生成同 mutex
  自比较守卫 → -Werror 失败；须以同一变量传参（已注释在代码中）

**最终成绩（同窗三路配对）**：mine **70~76us**（vs 优化前 75~77）；builtin 窗口敏感 35~48us；
配对比值 **46~68%（中位 ~52%）**，安静窗锚点（33.2us）折算 ~46%。精度 16/16 PASS。

### 4.5 性能测量协议与工具口径（关键发现）

- **pypto_pro kernel 对 msprof op 不可见**（同 Tensor 轮：私有 runtime libtile_fwk 绕过
  LD_PRELOAD 拦截）——pypto 侧统一用 torch_npu.profiler 的 kernel Duration(us)
- **两工具对同一 builtin kernel 读数差 1.55x**：npu_rms_norm V5 msprof op Task Duration ≈ 51.6us
  （kernel replay 模式，与历史 54.3us 锚点一致）vs torch_npu.profiler ≈ 33.2us（warm 稳态）
  ——比值口径必须同工具（profiler/profiler），msprof 锚点单列
- **共享机器争抢对测量的影响（重大）**：其他用户 msprof 任务运行期间，同一 kernel 读数
  74.5→92us 漂移 ~20%；正式数据必须在安静窗口采集（battery 脚本含竞争进程检查）
- 1 号卡实测比 0 号卡慢 ~10x（copy 0.55 vs 1.33TB/s、builtin 528 vs 34us）——历史数据全部来自
  0 号卡，跨卡数据不可比

---

## 5. 最终结果与达标判定（2026-09-16 22:00 定稿，含微优化轮）

- 精度：Pro 路径 V1–V6 6/6 + S1–S10 10/10 = **16/16 PASS**（每轮结构改动后全量回归；
  Tensor 路径同样 16/16）
- 性能 V5（主判定，最终配置：vf TRV=4 + UNPK 直读 + 双累加器 + 标量链交错）：
  **mine 70~76us（跨 11 组配对会话稳定）**；builtin 同窗 35~48us（窗口敏感）；
  **配对比值 46~68%，中位 ~52%**；对最安静窗 builtin 锚点（33.2us）折算 ~46%；
  builtin msprof 锚点 51.6us 单列。未达 95%
- 性能 V4（decode 对照）：mine 9.86us vs builtin 3.24us = 32.9%（M=1 单 block 列切分 vs
  builtin 多核列切分+跨核归约）
- 官方 pypto.rms_norm 对照（§4.4c）：gym 默认配方 8.5%，最优调优 28% —— 我们的实现比官方快
  2.3~8 倍，49~52% 即 pypto 0.2.1 该算子的实际上限
- 优化手段清单（全部尝试）：Tensor 轮 17 变体矩阵；Pro tile 列切分；vf 寄存器计算（bf16 通路
  探针 6 项）；TRV 2→4；官方调优目录旋钮全量核对（零适用）；UNPK 直读；双累加器；标量链交错；
  PipelineConfig（N/A）。结构性余量：输出端 bf16 打包无寄存器原语（4 项实测排除）+ tile 算子
  UB 往返 + MPMD 派发（Tensor 路径）

---

## 6. 计算图×泳道图驱动调优轮（2026-09-17 深夜，进行中）

### 6.1 根因定位手段：计算图（生成 kernel.cpp 逐指令）+ 泳道图（trace_view.json 时间线）

- **泳道图证据**（abc_final3 会话 trace_view.json，kernel 时间线逐条解析）：
  kernel 间 gap 中位仅 **0.5us**（p90 0.6us，300 个 kernel 总 gap 0.12ms）——
  launch/host 开销可忽略，**瓶颈全部在 kernel 内部**；
  同窗 PYPTO__k（两变体混跑）88/77us vs RmsNorm builtin 37us。
- **计算图证据**（build/k__a5__d0/tk_none/kernel.cpp，vf 最终版 435 行逐指令普查）：
  - 每 tile（TRV=4×4096 bf16）循环体静态构成：pass1 对循环 ×32 迭代每迭代
    8×(vlds UNPK+vcvt+vmul+vcadd+vadd)=40 向量指令；pass2 循环 ×64 迭代每迭代
    21 向量指令；TCVT(ob,xf) 内部 ~256；rstd 标量链 ~33 → **运行时 ~2913 向量指令/tile**。
  - 标量侧：每 chunk `min+plt_b32` 掩码 + 地址计算 ~2048 条/tile——而 V5 的
    N=4096 整除 128，**全部掩码恒为满**，纯浪费。
  - 70~76us ÷ 32 tile/block = 2.2us/tile，与 V-pipe 发射率推算吻合 →
    **V 发射带宽受限**（非 MTE/GM：MTE 每 tile 仅 32KB 入 + 32KB+128B 出，
    60GB/s/核下 ~1.06us/tile，可完全被 V 计算隐藏）。
- 派生优化项（bottleneck_derived，去重核对：Tensor 轮矩阵/官方旋钮/KB vec-08
  均未覆盖此组合）：
  1. **pass1 累加重构**：vcadd+vadd 两步/链-chunk → `vf.mul_add_dst` 单条 FMA
     元素级累加 + 每链末尾单次 reduce_sum（-512 向量指令/tile）。
  2. **掩码特化消元**：n 为编译期常量 → 满块一律 preg；尾块 0/1-trip 循环 +
     常量掩码（-75% 标量序列/tile）。
  - 尾块合规性：ZEROING 模式部分掩码会清 inactive lane（MERGING 0.2.1 不支持，
    知识卡片 vec-08 门控）→ 尾块单独 mul+masked reduce 合并，不共享累加器。
  - 嵌套调用地雷：`vf.add(vf.reduce_sum(...), ...)` 为 parser 错误
    （KB vec-row-reduce-broadcast 实测）→ 全部显式赋值。
  - 预期：向量指令 -17%（2913→~2428/tile）→ 70~76us → **~57-63us**（若纯 V-bound）。
  - 落选项：rstd 4 微存储合并（V-bound 下 +9 向量指令净负）、TCVT 输出回环
    消除（bf16 寄存器通路 0.2.1 实测封死）、TRV=8（UB 384KB 超限）、
    pass1/pass2 拆分释放 mutex8（rstd MTE3 本就不在关键路径）。

### 6.2 离线验证（设备被占窗口，CPU-only）

- **解析验证**（`to_kernel_def().parse_target_program`，无设备）：12 组 chunk 划分
  边界（对齐/rem=1/64/65/104/127/N=1 × 三 dtype）11/12 通过；唯一失败 n=8192 是
  UB 容量检查按预期拒绝（wrapper 本应路由 chunked 路径，非回归）。
- **AOT 编译验证**（`_compile_for_key()`，bisheng 纯 CPU，`k._arch='a5'`）：
  10/10 特化全部编译通过（~3s/个）——`vmula` 指令在 a5 存在且通过 -Werror
  自比较检查；嵌套调用/mask 常量/空循环全部合法。
- **新生成代码普查**（build/k__a5/tk_none/kernel.cpp）：
  - pass1 热循环每迭代 `vlds+vcvt+vmula`×8 链 = 24 向量指令（baseline 40），
    全 preg、**零 plt/min 标量序列**；
  - pass2 热循环每迭代 21 向量指令，全 preg、零掩码计算；
  - 运行时估算 **2917 → 2412 向量指令/tile（-17.3%）**，标量掩码/地址序列
    ~2048 → ~480（-75%）。

### 6.3 第一轮实测（2026-09-18 03:10 窗口）：-17% 指令未兑现，+3% 反退

- 精度：**16/16 PASS**（新体含全部尾块边界）；冒烟 8/8（含 chunked 回归）。
- 同窗三路配对（各 n=60）：base **76.81us**（p10 75.70/p90 77.71）｜
  new(fma2) **79.08us**（p10 78.02/p90 81.22）｜builtin 34.95us → **0.971x 反退**。
- 泳道复核（ab_vf2_r1 trace）：kernel 间 gap 中位 0.8us，launch 仍非因素；
  PYPTO__k 120 发射分布均匀，无尾部长尾——回归均匀分布在整个执行期。
- **假设修正**（指令 -17% 无效 → 重新归因）：
  - h1: fma2 体在**对齐 n**下 pt/ptb 16 个零初始化寄存器 + 8 reduce + 16 merge
    add ≈ +40 指令/tile 空转（尾块 0-trip 但初始化/合并不消）≈ +1.4us——可解释
    大部分回归；
  - h2: vmula 在 a5 的发射成本 > vmul+vcadd+vadd 之和的 1/2（FMA 单元吞吐减半?）；
  - h3: **UB 带宽受限**——fma2 未减少任何 UB 流量（vlds/vsts 数不变），
    若 UB 端口是瓶颈则指令数减少无效，+3% 正是 +40 指令/tile 的代价。
- **消融实验设计**（区分 h1/h2/h3，四路同窗）：
  - fma2t = 对齐体去掉全部尾块机制（无 pt/merge），纯「FMA+掩码消元」：
    若 ≈74us 则 h1 成立；若仍 ≈79 则 h2/h3；
  - nomask = 对齐体去掉尾块机制 + 原累加（vmul+vcadd+vadd）+ preg：
    纯「掩码消元」；若 ≈base 则掩码/标量序列无关紧要（h3 加强）；
    若明显 <base 则标量发射带宽曾是瓶颈（h1+h2 混合）。
  - 三臂都不动 UB 流量 → 若全部 ≈77±1，判 UB-bound，指令层调优到头。

### 6.4 四路消融定论（2026-09-18 03:42 窗口，同窗各 n=50）

| 臂 | 中位 | p10/p90 | vs base | vs builtin |
|---|---|---|---|---|
| base（旧 vf 最终版） | 72.72us | 70.73/74.23 | — | 1.828x |
| **fma2t**（FMA+掩码消元, 无尾块机制） | **55.35us** | 54.19/56.44 | **-23.9%** | **1.391x → 72%** |
| nomask（原累加+掩码消元） | 63.88us | 63.11/64.60 | -12.2% | 1.606x |
| builtin RmsNorm | 39.78us | 39.29/40.39 | — | 1.000x |

- **归因（可加性完美）**: 掩码消元 -8.8us（63.88 vs 72.72）+ FMA 累加 -8.5us
  （55.35 vs 63.88）= -17.3us ≈ fma2t 总收益；fma2 的 +24us 回归（79.08 vs
  55.35）独立于两者——**pt/ptb 16 个跨热循环存活的零初始化寄存器触发 bisheng
  寄存器溢出**（静态存活集远小于 256 但分配器保守；对齐 n 下尾块 0-trip
  也不消掉初始化与合并）。
- **h1（spill）证实、h2（vmula 贵）证伪**（fma2t<nomask 即 vmula 更快）、
  **h3（UB-bound）证伪**（标量/指令层消减有真实收益）。
- **vf3 终版设计**: 单一统一体——尾块**先行**（满块循环之前以掩码 FMA 打底,
  累加器从零起, ZEROING 清零 inactive lane 无害, 绕开 MERGING 缺失）+
  满块 preg FMA; 全程零额外存活寄存器; 对齐 n 时尾块 0-trip 与 fma2t 等价。
  全部 11 组边界特化（对齐/rem=1/64/65/104/127/N=1 × 三 dtype）离线 parse+
  AOT 编译通过。

### 6.5 vf3→vf4 迭代、二进制级排查与多窗口定稿（2026-09-18 04:00~04:50）

**vf3 反常**（67.94us, 慢于消融臂 fma2t 的 55.35）→ 归因: vf3 统一体在对齐 n 下
仍发射 0-trip 尾块循环——**死代码里的寄存器声明同样污染 bisheng 分配**
（fma2 的 pt 寄存器 +33%、vf3 的死循环 ~+9us, 同一机制第二次出现）。
→ **vf4**: 对齐 n 用完全无尾块代码的专用体（4 个体: 对齐/非对齐 × f32/b16,
  非对齐体保留尾块先行）; 离线 11 组边界 parse+AOT 全过。

**81us 离群窗口排查**（反汇编级）:
- fma2t 重构体 .so digest `ec659fee57fc` 与消融窗口 03:42 完全一致（内容哈希命名
  验证复现忠实）;
- vf4 与 fma2t 的生成 kernel.cpp **逐字节相同**（diff=0）; 两 .so 仅差 256B
  （.aicore_binary 符号名长度, 机器码相同）;
- launch 路径（k__a5__d0）formal 窗口产物 = vmula×8/RegTensor=70/digest
  `3846c0611ea1` = AOT vf4 ✓。
- **结论: 55/81/63-68/79 测的是同一份代码**——双峰为运行时/环境态。

**多窗口裁决**（同一 vf4 二进制, 位置对照排除发射次序伪影）:

| 窗口 | vf4 | base | 判定 |
|---|---|---|---|
| 03:42 消融 | 55.35 | 72.72 | -24%（快态） |
| 04:03 离群 | 81.07 | 76.94 | +5%（慢态, builtin 34.4 同窗偏离） |
| 04:33 复测 | 63.3~67.8（连续+位置1/2） | 72.0~73.9 | -9~12% |
| 04:44 formal | ~78.8~79.1 | 75.6~75.8 | +4%（rep1 base=748us 证 co-tenant 突发） |

- 位置对照（C 相: base@0=72.0≈base@3=72.0; vf4@1=67.8≈vf4@2=63.3）排除位置效应;
  连续独跑（Phase A: vf4 65.05 vs base 73.86）与交错一致。
- 慢态窗口与 co-tenant 活动相关（rep1 的 10x 突发为直接证据; §4.3 同类现象）。
- **裁决: 交付 vf4**——安静/常态窗口净优 9~24%, 慢态窗口至多 +5%; 结构上
  -17% 向量指令/-75% 标量序列/寄存器压力最低（70 vs 119 声明）。

**本轮最终口径**（V5 主判定, 同窗配对）:
- mine(vf4) 安静窗 **63~68us**（最快观测 55.35）, base 72~77, builtin 34.4~39.8;
- 配对比值安静窗 **~1.7x（≈60%）**, 最优窗口 1.39x（72%）;
- 精度: **16/16 PASS**（04:03 窗口 vf4 全量 spot + smoke 8/8 + 消融正确性门）。

### 6.6 本轮经验沉淀（新增语言级暗坑, 文档未提）

1. **vf 体内死代码不免费**: 跨热循环存活的寄存器（pt 部分和, +33%）或 0-trip
   循环内的寄存器声明（+~9us）都会恶化 bisheng 主循环分配——特化体必须把
   不执行的路径从源码级剔除, 不能靠 0-trip 循环。
2. **掩码消元的真实收益**: n 为编译期常量时, 每 chunk 的 min+plt_b32 序列
   （~75% 标量指令）实测值 -12%——标量发射带宽与向量共享, 消元有实际收益。
3. **vmula（vf.mul_add_dst）是净收益**: 替代 vcadd+vadd 对, 实测 -12%
   （fma2t 55.35 vs nomask 63.88）; 精度更优（无中间舍入）。
4. **尾块先行**: ZEROING 语义下掩码 FMA 打底（累加器从零起）绕开 MERGING
   缺失——尾块处理不需要任何额外寄存器。
5. **共享机器双峰**: 同一二进制 55~81us 双峰（±45%）, base 仅 ±6%——
   新 kernel（更密发射）对 co-tenant 状态更敏感; 正式数据必须多窗口 + 同窗
   配对 + 位置对照, 单窗口结论不可信。

---

## 7. Tensor 轮（2026-09-18 09:10~11:00）：K 配置合入 + native16

### 7.1 优化点定位（计算图流量分析 + 既有矩阵复盘）

- **复盘发现**：17 变体矩阵的最优 K 配置（sched+nbuf+unroll[64,16,4]，159us）
  **从未合入交付版 rmsnorm.py**——当时直接切去 Pro 路线，交付版仍是朴素配置
  （unroll[4,2,1] 无旋钮，~344us）。
- **计算图流量分析**（逐 tile UB 字节核算）：主路径每 [4,4096] tile ~712KB
  （gamma cast 24 + x cast 96 + mul 128 + sum 64 + norm 128 + weighted 144 +
  输出 cast 96 + assemble 32）——每中间量物化。
- **native16 结构优化**（矩阵从未触碰算子链/dtype 域）：pass2 缩放改 bf16 原生域
  （x_t×rstd_b×gamma 直出 y），省 gamma cast + 输出 cast + 缩放读 32KB 而非
  64KB → **~712→~456KB/tile（-36%）**，逐迭代 8→6 tile op。
  约束合规：pass1 保持 fp32（rstd 单独比对 1e-4 不容 bf16 平方舍入）；y 双重
  舍入 ~1.2% << bf16 容差裕度（RMSNorm 归一化后 |y|~O(1)·|gamma|，V2 大值域
  同样安全）；fp16 容差 1e-3 过紧不启用；tile_m==1 有 [1,1] 标量化陷阱不启用。

### 7.2 实测（同窗三/四路配对，makespan 口径，含 builtin 位置）

| 臂 | 中位 makespan | 备注 |
|---|---|---|
| base（原交付版） | 349.6~359.6us | nk/call=3 |
| konly（K 配置合入） | **214.5us**（p10 188.2） | **-40%，本轮最大单项** |
| k+n16（+native16） | **207.5us**（p10 184.5） | native16 增量 -3.3% |
| tm8-large（TILE_M=8 列切分结构） | 225.5us vs main 230.2 | **无增益，拒绝**（列切分 2x 迭代抵消派发减半） |
| builtin | 43~58us（窗口受扰，p90 达 118） | |

- 精度：**16/16 PASS**（--impl tensor --spot，k+n16 配置）+ smoke 8/8
  （V5/V2 大值域/S4 非对齐 tm=3/V6 fp16 回归/V3 fp32/V4/S7 chunked/tm=2 边界）。
- 归因：朴素工作点（标量/dispatch 主导）下 native16 单独无效（344.6 vs 342.6，
  1.005x）；K 工作点（vec 0.57）下兑现 -3%。**UB 流量非 Tensor 当前瓶颈**。

### 7.3 Tensor 天花板评估（对"理论上限 60%"的实证回应）

- 当前最好：同窗 ~207us（安静 p10 ~184；历史干净窗 K 配置 159us）vs builtin
  34~58us → **配对 ~3.7~4.6x（22~27%）；历史最优窗口 2.9x（34%）**。
- 剩余结构性墙：① 3-launch MPMD 图切分（makespan 含跨 launch 间隙，
  unroll 扫描不改 nk/call=3）；② AICPU 逐迭代派发（TILE_M=8 减半派发无收益
  → 派发粒度是迭代级而非 tile 级）；③ 每中间量 UB 物化已减 36% 仅换 3%
  → 非 UB-bound。
- **结论：60% 上限在 pypto 0.2.1 Tensor MPMD 栈上对本算子不可达**；实证
  天花板 ~34%（干净窗）。已合入的 -40%+(-3%) 是该栈上可兑现的优化；
  余下为 dispatch/launch 结构性开销，Tensor API 无表达手段绕开
  （Pro SPMD 单 kernel 无此层——这正是两路线的分野）。

---

## 8. pypto-gym 官方仓 RMSNorm 盘点与同窗实测（2026-09-18 14:26~14:45）

用户指向 gitcode.com/cann/pypto-gym。盘点：5 处 rmsnorm 实现——
KB 样例 `norm_softmax_rms_l2/rmsnorm_k`（Pro tile-op, fp32, 无 gamma/rstd）、
gym 高阶 API 配方 ×3（gutenocr tile[128,2048]、spatial_ssrl/qwen3 tile[128,128]+stitch）、
phi_3 手写 tile（本项目 Tensor 版的骨架来源）。
注：KB 样例的 `pl.row_sum/row_expand_mul` 经 parser op 表别名（`sum→row_sum`）
在 0.2.1 原样可跑，无需适配。

同窗实测（单窗口多 session，首锚 builtin=33.2us 与历史安静锚点吻合；两轮复跑一致）：

| 实现 | 形态 | 测试 shape | 结果 |
|---|---|---|---|
| **KB rmsnorm_k 原版** | Pro tile-op TR=8, 32blk | 原生 [8192,1024] fp32 | **17.5us / GM(r+w) 3.66TB/s**——复现其标称 17.45us/3.74TB/s ✓（协议互证） |
| KB 结构移植 V5 全合同（TR=8 列切分两趟 = 本仓 `_build_chunked`） | Pro tile-op | [8192,4096] bf16, 32blk | **216.5us**（vs builtin 6.5x） |
| gym spatial 配方（tile 128²+stitch128） | Tensor MPMD | V5 bf16 | **621.5us**（18.7x；与 §4.4c 的 616.5us 一致） |
| gym gutenocr 配方（tile[128,2048]） | Tensor MPMD | V5 bf16 | **编译失败**：fp32 中间量 128×2048×4=1MB > UB 248KB（配方对 shape 敏感） |
| gutenocr 配方族缩 tile（8×2048） | Tensor MPMD | V5 bf16 | **283.6us**（8.5x） |
| （对照）本仓 Pro vf4 | Pro vf | V5 bf16, 64blk | 本窗 79.8~87.0（机器慢态；安静窗 63~68，双峰见 §6.5） |
| （对照）builtin | — | V5 bf16 | 33.2~34.7 |

结论：
1. **gym 无一实现逼近 builtin 或本仓实现**：KB tile-op 结构在 V5 全合同下 216.5us
   （与调优后 Tensor MPDD 207us 同墙——tile 算子 UB 往返/MPMD 派发），是 vf4 慢态
   的 2.7x；高阶 API 配方 283~621us 或不可编译。
2. KB 原版 17.5us 的快有其前提：fp32 单 tile 整行（[8,1024]=32KB）、无 gamma、
   无 rstd、无 dtype cast——纯 4 趟 tile 链在 32MB 数据上 vec 0.91。该结构无法
   平移到 V5 bf16 全合同：DN 对齐需 TR=8 → 整行 fp32 tile 128KB 超 UB → 只能
   列切分两趟（2x GM 读）+ cast/gamma/rstd 共 ~7 趟 UB——正是 §4.4 阶段一
   107.8us（vec 0.989 饱和）与本次 216.5us（含跨列块累加）的同一堵墙。
3. 0.2.1 该算子的实现上限排序不变：**Pro vf 寄存器计算（本仓 vf4）> Pro tile-op
   ≈ Tensor MPDD 调优后 > 高阶 API 配方**。

---

## 9. 环境变更重测（2026-09-21 17:40~18:05）：MPMD 派发空泡已消失

**用户请求重跑 rmsnorm_tensor_base.py 泳道时发现链式环境事件**：
1. 编译失败 `TMULADDDST 不存在` → 排查发现 **9/18 15:04 有人安装了 CANN 9.3.0**
   （`ascend-toolkit/latest` 已指向 9.3.0；9.3.0 的 pto 指令名回归 `TMULA`——恰是
   conda wheel 原始代码，即 §1 的补丁在 9.3.0 下反向失效）。
2. 处置：本次运行显式钉回 `cann-9.2.0/set_env.sh`（补丁匹配、历史同源），编译恢复。
3. **新鲜泳道（交付物/tensor_base_fresh_*.json/log）显示 AIV util 93~98%、
   Wait 仅 ~2%**——与 9/18 捕获（util ~65%、Wait ~35%）天壤之别。

**判决实验**（区分"交错伪影" vs "环境变更"，同 9/18 三臂交错协议）：

| 臂 | 9/18 | 9/21 | 变化 |
|---|---|---|---|
| base | 349.6~359.6 | **193.8** | **-45%** |
| konly | 214.5 | 174.5 | -19% |
| k+n16 | 207.5 | 174.8 | -16% |
| builtin | 43.3 | 43.8 | ±0 |

- base 背靠背(197.8)≈交错(193.8)——交错惩罚消失；kernel_sum(401.8)>makespan(197.8)
  → **3 个 launch 现已大幅重叠执行**（旧环境近似串行）。
- **结论：9.3.0 安装连带更新了驱动/AICPU 调度运行时，MPMD 派发空泡被系统性消除**。
  §7.3 的"~35% 派发空泡"归因仅适用于旧驱动环境，需加环境戳。

**修正后的 Tensor 现状（新环境）**：
- k+n16（终版）174.8us vs builtin 43.8 → **4.0x（25%）**；K 配置增益从 -40% 缩至
  -10%（大 unroll 对派发的敏感性随空泡消失而降低）；native16 增益仍 ~0。
- Tensor/Pro/builtin 排序不变，但 Tensor 的"结构性墙"组成改变：派发空泡（已消除）
  → 剩余为 tile 算子 UB 往返 + 3-launch 结构（现已重叠、代价变小）。
- **经验**：共享机器上跨天对比必须校验环境指纹（CANN 版本/驱动时间戳），
  本仓历史数据需按"≤9/18 15:04（旧驱动）"与"之后（新驱动）"分代标注。
