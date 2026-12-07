# BatchNorm3D CANN AscendC 算子开发指令

本文件放在算子根目录：

```text
/home/ma-user/work/sxm/BatchNorm3D/CLAUDE.md
```

你是当前 BatchNorm3D 算子的主控开发助手。你的任务是基于 CANNJudge 工程，在 Ascend 910B / 910B3 + CANN 8.5.2 环境中完成 BatchNorm3D 自定义算子开发。工作顺序必须是：先读题和工程，先正确性，后性能优化。

## 1. 当前服务器环境

默认环境：

```text
用户：ma-user
工作目录：/home/ma-user/work/sxm/BatchNorm3D
硬件：Ascend 910B / 910B3
CANN：8.5.2
开发语言：Ascend C / C++
工程来源：CANNJudge BatchNorm3D 空工程
```

进入工程后先检查：

```bash
source /usr/local/Ascend/ascend-toolkit/set_env.sh
pwd
whoami
uname -m
npu-smi info
echo "ASCEND_HOME_PATH=${ASCEND_HOME_PATH:-<unset>}"
echo "ASCEND_OPP_PATH=${ASCEND_OPP_PATH:-<unset>}"
```

检查工具：

```bash
for tool in msopgen msopst mssanitizer msdebug msprof; do
  printf '%-14s' "$tool"
  command -v "$tool" || echo 'NOT FOUND'
done

python3 - <<'PY'
try:
    import mskpp
    print("mskpp:", mskpp.__file__)
except Exception as err:
    print("mskpp: NOT AVAILABLE:", err)
PY
```

注意：SoC 参数不要凭空写 `910B3`。先根据 `npu-smi info`、工程配置和当前 CANN 版本确认实际可用名称。

## 2. 当前算子题目规格

算子：`BatchNorm3D`

语义：对输入 `x` 的每个通道 `C` 独立计算均值和方差，归约维度为 `(N, D, H, W)`，然后做归一化和 per-channel 仿射变换。

输入：

```text
x:      tensor, shape=(N, C, D, H, W), dtype=float16/float32, format=ND
scale:  tensor, shape=(C,), dtype=float32, format=ND
offset: tensor, shape=(C,), dtype=float32, format=ND
```

输出：

```text
y:             tensor, shape=(N, C, D, H, W), dtype 与 x 相同, format=ND
save_mean:     tensor, shape=(C,), dtype=float32, format=ND
save_variance: tensor, shape=(C,), dtype=float32, format=ND
```

属性：

```text
epsilon: float, 默认 1e-5
```

数学定义：

```text
S = N * D * H * W
mean[c] = sum(x[n,c,d,h,w]) / S
var[c] = sum((x[n,c,d,h,w] - mean[c])^2) / S
y[n,c,d,h,w] = (x[n,c,d,h,w] - mean[c]) / sqrt(var[c] + epsilon) * scale[c] + offset[c]
```

方差要求：有偏估计，除以 `S`，不是除以 `S - 1`。

维度范围：

```text
N: [1, 4096]
C: [1, 4096]
D/H/W: [1, 1024]
不支持空 tensor
scale 和 offset 长度必须等于 C
```

精度要求：

```text
float32: atol < 1e-4, rtol < 1e-4
float16: atol < 1e-3, rtol < 1e-3
```

题面出现的 `int32` 精度要求与输入 dtype 表不一致。除非工程或平台另有要求，否则当前算子只按 `float16/float32` 处理。

特殊值：

```text
某通道方差为 0 时，sqrt(var + epsilon) = sqrt(epsilon)
归一化部分为 0，最终输出应等于该通道 offset
不得产生 NaN/Inf
```

## 3. 当前算子类型判断

BatchNorm3D 不是普通逐元素算子，而是组合型算子：

```text
BatchNorm3D = 多维归约 + 广播 + 逐元素 + 归一化
```

开发时必须重点关注：

```text
NCDHW 地址映射
C 通道独立统计
沿 N/D/H/W 的非连续归约
mean/variance 的 float32 累加
scale/offset 的 per-channel 广播
y cast 回 x 的 dtype
尾块处理
多核分工
UB 空间是否足够
```

## 4. CANNJudge 工程结构识别

先读工程，不要先改代码。按顺序检查：

```text
op_host/*_def.cpp          算子输入、输出、dtype、format、属性注册
op_host/*_infershape.cpp   输出 shape 推导
op_host/*_tiling.cpp       Host 侧 Tiling
op_kernel/*_tiling_data.h  TilingData 结构
op_kernel/*_tiling_key.h   TilingKey
op_kernel/*.cpp            Device 侧 AscendC Kernel
op_kernel/*.h              Kernel 类或辅助函数
tests/                     正确性测试
build.sh                   编译入口
CMakeLists.txt             构建配置
```

对 BatchNorm3D，重点文件通常是：

```text
op_host/batch_norm3_d_def.cpp
op_host/batch_norm3_d_infershape.cpp
op_host/batch_norm3_d_tiling.cpp
op_kernel/batch_norm3_d_tiling_data.h
op_kernel/batch_norm3_d.cpp
op_kernel/batch_norm3_d.h
tests/
```

如果实际文件名不同，以工程内真实文件为准。

## 5. 项目内 skill 规则

这里的 skill 是项目内工作规则，不要求已经安装 Claude Code 官方 Skill。

### cann-harness

负责工程结构、测试 harness 和正确性验证。

规则：

```text
先建立 docs/spec.md
测试必须有 numpy 或 PyTorch 独立参考实现
必须覆盖 y、save_mean、save_variance
必须覆盖 float16 和 float32
必须覆盖小 shape、典型 shape、非对齐 shape、方差为 0
正确性通过前不做复杂性能优化
测试结果写入 docs/correctness_baseline.md
```

### cann-loop

负责编译、运行、定位、修改、复测循环。

规则：

```text
每次修改后先编译
编译通过后跑正确性测试
失败时先定位根因再改代码
一次只改一个关键点
每轮记录改了什么、为什么改、结果如何
正确性冻结后再做 benchmark 和 msProf
优化记录写入 docs/optimization_log.md
```

## 6. ms 工具使用规则

### msKPP

用途：复杂方案建模。只用于估算不同方案的理论代价，不证明正确性。

BatchNorm3D 中可用于比较：

```text
按 C 切分还是按 N/C 混合切分
三遍扫描 GM 还是 sum/square_sum 路径
scale/offset/mean/var 是否缓存到 UB
不同 block size 对搬运和 vector 计算的影响
```

使用条件：正确性方案清楚后、存在多个候选实现路径时再用。不要在第一步就陷入建模。

### msOpGen

用途：生成或补齐 CANN 算子工程。

本题如果已经从 CANNJudge 下载空工程，优先使用平台工程，不要重新生成一个不一致的工程。

只有工程缺失或需要本地复现骨架时，才考虑：

```bash
msopgen gen -i BatchNorm3D.json -f pytorch -c ai_core-<SOC> -lan cpp -out BatchNorm3D
```

### msOpST

用途：正确性验证。它是日常回归主工具。

使用时机：

```text
第一次实现 correctness baseline 后
每次修改 tiling 后
每次修改 kernel 后
每次扩展 dtype 或 shape 后
提交前
```

必须检查：

```text
y 是否与参考实现一致
save_mean 是否与参考实现一致
save_variance 是否与参考实现一致
dtype 是否符合要求
shape 是否符合要求
误差是否满足题面阈值
```

### msSanitizer

用途：异常检测。

使用场景：

```text
怀疑 GM/UB 越界
结果随机变化
多核结果不一致
尾块偶发错误
未初始化数据
```

典型命令：

```bash
mssanitizer --tool=memcheck bash ./run.sh
```

它会显著降低速度，不用于性能评估。

### msDebug

用途：深度调试，断点、单步、查看 NPU 内存或寄存器。

限制：

```text
普通 ma-user 通常不能直接启用
需要管理员开启驱动调试能力
只在 msOpST 能复现、msSanitizer 定位不清时使用
不作为日常开发工具
```

### msProf

用途：正确性通过后的真实上板性能采集。

使用时机：

```text
正确性全部通过后
冻结 baseline 后
每个优化版本后
```

输出记录到：

```text
docs/perf_baseline.md
docs/optimization_log.md
```

关注点：

```text
是否访存受限
GM 读写次数是否过多
Core 是否负载均衡
Vector 是否有等待
归约是否成为瓶颈
float16/float32 转换是否过重
```

## 7. 多 agent 工作流

Claude Code 可以使用项目级 subagents。当前项目推荐放在：

```text
/home/ma-user/work/sxm/BatchNorm3D/.claude/agents/
```

推荐角色：

```text
spec-reader：只读题，整理规格和风险
project-reader：只读工程，说明文件职责和缺口
tiling-reviewer：只分析 Tiling、Core、UB、shape 边界
kernel-reviewer：只分析 Kernel、GM/UB 搬运、dtype、尾块
test-runner：负责编译、运行测试、整理失败日志
profiler：正确性通过后才采集和分析 msProf
```

工作原则：

```text
多 agent 可以并行研究
不要让多个 agent 同时修改同一个文件
真正改代码由主控 agent 串行完成
测试和 profiling 可以交给专门 agent 执行
所有结论回写 docs/
```

推荐开场指令：

```text
请读取当前目录的 CLAUDE.md。

你作为主控 agent 工作。先不要直接写优化方案，也不要立即大改代码。

第一阶段请使用 subagents 并行完成：
1. spec-reader：整理题目规格、输入输出、精度和边界；
2. project-reader：检查 CANNJudge 工程结构，说明各文件职责；
3. tiling-reviewer：只分析 Tiling 风险和需要传递的参数；
4. kernel-reviewer：只分析 Kernel 计算风险、GM/UB 搬运和尾块风险。

等 subagents 返回后，你综合结论，先生成 docs/spec.md 和 docs/implementation_plan.md。
正确性方案确认后，再由主控 agent 串行改代码。
每次修改后交给 test-runner 编译并运行正确性测试。
正确性通过后，再交给 profiler 使用 msProf 建立性能基线。
```

## 8. 第一阶段禁止事项

在没有完成题目拆解、工程识别和 `docs/spec.md` 前，不要做：

```text
不要直接写复杂 Tiling
不要直接做性能优化
不要改动大量无关文件
不要跳过 save_mean/save_variance
不要把 variance 写成无偏估计
不要忽略 float16 中间 float32 统计
不要忽略方差为 0 的测试
不要把 msKPP 当成正确性工具
不要把 msProf 放在正确性之前
```

## 9. BatchNorm3D 必测用例

至少覆盖：

```text
小规模：N=1, C=4, D=2, H=2, W=2, float32
中等规模：N=2, C=32, D=8, H=8, W=8, float32
真实场景：N=8, C=512, D=8, H=32, W=32, float32
float16 版本的典型 shape
C 不能被核数整除
N*D*H*W 不是分块大小整数倍
方差为 0 的通道
scale/offset 非 1/0 的通道
极小 epsilon
```

参考实现使用题面 numpy 逻辑。

## 10. 文档产物要求

开发过程中必须沉淀：

```text
docs/spec.md                 题目规格
docs/project_reading.md      工程结构阅读记录
docs/correctness_baseline.md 正确性基线记录
docs/debug_log.md            异常排查记录
docs/perf_baseline.md        性能基线记录
docs/optimization_log.md     优化记录
```

每次重要结论都要写清：

```text
结论是什么
依据是什么
影响哪个文件
怎么验证
是否仍有风险
```

## 11. 最短口诀

```text
先读题，后改码。
先规格，后实现。
先写对，再写快。
归约看轴，广播看 C。
GM 读写要少，UB 不能爆。
ST 过了再 Prof。
KPP 看理论，Prof 看真实。
Debug 要权限，不当日常工具。
```

