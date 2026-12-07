# BatchNorm3D 实现计划 —— correctness baseline（implementation_plan.md）

> 本计划只覆盖**正确性基线**。不包含复杂性能优化（S 维切分、跨核归约、n 分组合并搬运、sum+sumsq 单遍统计等一律不做）。
> 配套文档：[spec.md](./spec.md)（规格）、[project_reading.md](./project_reading.md)（工程现状）。

## 1. 目标

使 BatchNorm3D 在 float16/float32 上通过全部必测用例（spec.md §10），y / save_mean / save_variance 三输出与 numpy golden 一致，达到题面精度。正确性冻结后（写入 `docs/correctness_baseline.md`）才进入优化阶段。

## 2. 总体方案（baseline）

```text
切分策略：只沿 C 切分。每核独占一组通道，一个通道的统计只在一核内完成。
          blockDim = min(AIV核数, C)，通道块划分（每核 channelsPerCore = ceil(C/blockDim)）
          → 无 workspace、无跨核同步、无原子加，各核写区间不重叠
统计算法：中心化两遍（与 numpy golden 算法同构）
          pass1 读 x 累加 sum → mean = sum / S
          pass2 读 x 累加 sum((x-mean)^2) → var = max(sqSum/S, 0)
          pass3 读 x 做 y = (x-mean)*invStd*scale + offset，cast 回 x dtype 写回
          → 3 读 1 写 GM。比 sum+sumsq 单遍多一趟读，但彻底规避灾难性抵消（spec.md §11.3），
            与 golden 数值路径一致。sum+sumsq 留作优化阶段候选（需大均值用例验证）
dtype：fp16 输入搬入 UB 后先 Cast 到 fp32 缓冲再参与全部计算；输出前 Cast 回 fp16。
       save_mean/save_variance 恒 fp32。
搬运：GM↔UB 一律 DataCopyPad（精确字节长度，尾块安全）；UB 缓冲 32B 对齐。
数值：全程 int64 地址/长度；var clamp >= 0；invStd = rsqrt(var+eps)；eps 由 host 透传（缺省兜底 1e-5）。
```

决策记录：kernel-reviewer 建议"一遍 sum+sumsq（2 读 1 写）"，tiling-reviewer 建议"中心化两遍"。主控裁决取**中心化两遍**：与 golden 同构、无抵消风险、代码结构三 pass 高度相似；多一趟读只损失 baseline 性能（约 33% GM 流量），符合"先写对，再写快"。必测用例 #11（大均值小方差）作为该决策的安全网。

## 3. TilingData 重设计（op_kernel/batch_norm3_d_tiling_data.h）

```cpp
struct BatchNorm3DTilingData {
    int64_t n;                // N
    int64_t c;                // C
    int64_t d, h, w;          // D/H/W（校验/日志/后续优化用）
    int64_t dhw;              // D*H*W（通道内连续块长度）
    int64_t nStride;          // C*DHW（同通道跨 n 步长）
    int64_t s;                // N*DHW（归约长度，有偏方差分母）
    int64_t ubFactor;         // 单次 GM↔UB 搬运元素数
    int64_t ubLoopCnt;        // ceil(DHW / ubFactor)
    int64_t dhwTail;          // 尾块长度 = DHW - (ubLoopCnt-1)*ubFactor
    int64_t channelsPerCore;  // ceil(C / blockDim)
    int64_t blockDim;         // 实际参与核数
    float   eps;              // epsilon（host 兜底 1e-5）
    float   pad;              // 4B padding（保持 8B 对齐、UT dump 确定）
};
// 约 120B << 4096B（UT CreateCap 上限），POD、8B 对齐、host 全字段显式赋值
```

约束：该结构是 host tiling / kernel / 两份 UT 的公共契约；任何改动同轮同步 `op_host/batch_norm3_d_tiling.cpp`、`tests/ut/op_host/test_batch_norm3_d_tiling.cpp`、`tests/ut/op_kernel/test_batch_norm3_d.cpp`。host 与 device 布局一致性靠共享同一头文件。

TilingKey 保持 1 bit：`0=fp16(half 实例)、1=fp32(float 实例)`。删除 tiling.cpp 中 bf16 死分支，dtype→key 白名单化（其余 GRAPH_FAILED）。

## 4. Host 侧实现

### 4.1 infershape（op_host/batch_norm3_d_infershape.cpp）

```text
1. 校验 x rank == 5；各维 > 0（不支持空 tensor）；scale/offset shape == {C}（与 x shape[1] 一致）
2. y shape = x shape
3. save_mean shape = save_variance shape = {C}
4. 非法输入返回 GRAPH_FAILED
```

### 4.2 tiling（op_host/batch_norm3_d_tiling.cpp）

```text
1. 读 shape（x）；读 epsilon 属性（GetAttrPointer<float>(0)，判空兜底 1e-5）
2. 校验（同 infershape），非法 GRAPH_FAILED
3. int64 计算 DHW / nStride / S
4. coreNum = GetCoreNumAiv()（不硬编码）；blockDim = max(1, min(coreNum, C))
   channelsPerCore = ceil(C / blockDim)
5. ubFactor：按 dtype 保守取值（fp32 4096、fp16 8192），clamp 到 [1, DHW]
   ubLoopCnt = ceil(DHW / ubFactor)；dhwTail = DHW - (ubLoopCnt-1)*ubFactor
6. workspace[0] = 0（无跨核归约）
7. TilingKey：DT_FLOAT16→0，DT_FLOAT→1，其余 GRAPH_FAILED
8. SetBlockDim(blockDim)
```

注意 UT faker 环境（64 核 / 256KB UB）与真实 910B3（20 核 / 192KB）不同：tiling 只依赖平台查询接口，UT 期望值按 faker 环境参数计算（例如 C=4 时 blockDim=4）。

## 5. Kernel 实现（op_kernel/batch_norm3_d.h）

### 5.1 Init

```text
保存 6 个 GM 句柄：xGm/yGm（T*，长度 N*C*DHW）、scaleGm/offsetGm/meanGm/varGm（float*，长度 C）
保存 tiling 字段；cBegin = blockIdx * channelsPerCore；cEnd = min(cBegin + channelsPerCore, C)
InitBuffer：in 队列（T，BUFFER_NUM×ubFactor）、out 队列（T，同）、workF32（4B×ubFactor，fp16 路径的 cast/计算缓冲）、
           sqBuf（4B×ubFactor）、redBuf（ReduceSum 临时，256B）、valBuf（32B，标量搬运）
fp16 路径 tile=8192 时 f32 work 32KB，注意预算（见 §7）；fp32 路径 work 缓冲可省（直接算）
```

### 5.2 Process 主循环（伪代码）

```text
if (cBegin >= C) return;                    // 空核直接退出（无任何跨核同步，不会死锁）
for c in [cBegin, cEnd):
    // pass1: sum
    float sum = 0
    for n in [0, N):
        base = (n*C + c) * DHW
        for off in [0, DHW) step ubFactor:
            len = min(ubFactor, DHW - off)
            in = AllocTensor<T>(); DataCopyPad(in, xGm[base+off], len*sizeof(T)); EnQue/DeQue
            f = (T==half) ? Cast(workF32, in, len) : in
            ReduceSum(red, f, redBuf, len); sum += red.GetValue(0)   // 注意 V→S 同步
            FreeTensor(in)
    mean = sum / float(S)
    // pass2: 中心化平方和
    float sqSum = 0
    for n in [0, N):
        base = (n*C + c) * DHW
        for off in [0, DHW) step ubFactor:
            len = min(ubFactor, DHW - off)
            in = AllocTensor<T>(); DataCopyPad(in, xGm[base+off], len*sizeof(T)); EnQue/DeQue
            f = (T==half) ? Cast(workF32, in, len) : in
            Adds(f, f, -mean, len)               // 中心化
            Mul(sqBuf, f, f, len)                // 平方（独立缓冲，不破坏 f）
            ReduceSum(red, sqBuf, redBuf, len); sqSum += red.GetValue(0)
            FreeTensor(in)
    var = max(sqSum / float(S), 0.0f)            // clamp >= 0
    // per-channel 标量：取 scale[c]/offset[c]（GM→UB 小拷贝→GetValue，注意 MTE2→S 同步），每通道只取一次
    invStd = rsqrt(var + eps)
    a = scaleC * invStd
    b = offsetC - mean * a
    // 写 save_mean[c] / save_variance[c]（f32，DataCopyPad 4B）
    // pass3: 归一化 + 仿射 + cast 回写
    for n in [0, N):
        base = (n*C + c) * DHW
        for off in [0, DHW) step ubFactor:
            len = min(ubFactor, DHW - off)
            in = AllocTensor<T>(); DataCopyPad(in, xGm[base+off], len*sizeof(T)); EnQue/DeQue
            f = (T==half) ? Cast(workF32, in, len) : in
            Muls(f, f, a, len); Adds(f, f, b, len)
            out = AllocTensor<T>()
            (T==half) ? Cast(out, f, len) : DataCopy(out, f, len)
            EnQue(out); DeQue; DataCopyPad(yGm[base+off], out, len*sizeof(T)); FreeTensor(out); FreeTensor(in)
```

要点（来自 kernel-reviewer 风险表）：
- 循环固定 `for n / for off`，`len=min(ubFactor, DHW-off)`，**永不跨通道**；vector 指令一律传真实 len（尾块残留不进归约）。
- 所有 GM 搬运 DataCopyPad；UB 分配 32B 对齐。
- ReduceSum 后 GetValue、MTE2 搬运后 GetValue 都要保证同步（V→S / MTE2→S）。
- fp32 路径中 workF32 缓冲可不分配（f 直接用 in 队列 tensor）。
- 队列 tensor 严格 Alloc→EnQue→DeQue→Free；输出用 out 队列独立 tensor。

## 6. 测试改造

| 文件 | 改动 |
|---|---|
| `tests/ut/op_kernel/batch_norm3_d_data/gen_data.py` | 参数化：shape/dtype/eps/scale/offset 可配置；数据模式支持全 1（方差 0）、随机（固定种子）、大均值小方差、per-channel 差异；输出多组 `*_input_*.bin` / `*_golden_*.bin` |
| `tests/ut/op_kernel/test_batch_norm3_d.cpp` | 参数化多 case：从数据目录读 bin（x/scale/offset），写 y/save_mean/save_variance 三个 output bin；覆盖 mode 0（fp16）与 mode 1（fp32）两条 tiling key |
| `tests/ut/op_host/test_batch_norm3_d_tiling.cpp` | 按新 tiling 重算期望（faker 环境 64 核/256KB）：至少覆盖 fp32/fp16、C=4（<核数）、C 非核数整倍、多 shape；校验 TilingData 字段、blockDim、workspace={0} |
| `tests/ut/op_host/test_batch_norm3_d_infershape.cpp` | **新增**：正确 shape 推导、rank!=5、空 tensor、scale/offset 长度!=C 的报错路径；挂进 `tests/ut/op_host/CMakeLists.txt` |
| `tests/ut/op_kernel/batch_norm3_d_data/compare_data.py` | 复用；增加"方差 0 通道 y 与 golden 的绝对误差"兜底断言（绕开 1e-6 clamp 的假敏感） |

必测用例矩阵：spec.md §10 的 11 项全部落进 gen_data.py 用例清单（含 fp16 版本用例 #4、#10）。

## 7. UB 预算（910B3：UB 192KB）

| 路径 | tile | in 队列(×2) | out 队列(×2) | f32 work | sqBuf | 小缓冲 | 合计 |
|---|---|---|---|---|---|---|---|
| fp32 | 4096 | 32KB | 32KB | 0（直接用 in） | 16KB | ~1KB | ~81KB ✓ |
| fp16 | 8192 | 32KB | 32KB | 32KB | 32KB | ~1KB | ~129KB ✓（留 ~60KB 余量） |
| fp16（保守） | 4096 | 16KB | 16KB | 16KB | 16KB | ~1KB | ~65KB ✓ |

host 与 kernel 共享同一预算口径（实现时在 tiling 与 kernel 注释中固化常量）；ubFactor 由 host 计算下发，kernel 不硬编码。UT faker UB=256KB > 192KB，同样方案安全。

## 8. 需修改文件清单

**必改（核心）：**
```text
op_kernel/batch_norm3_d_tiling_data.h         重设计 TilingData
op_host/batch_norm3_d_tiling.cpp              重写（校验/切分/参数计算）
op_host/batch_norm3_d_infershape.cpp          修正 + 校验
op_kernel/batch_norm3_d.h                     核心 kernel 实现
```

**必改（测试契约，与 tiling 同轮同步）：**
```text
tests/ut/op_host/test_batch_norm3_d_tiling.cpp          重算期望 + 扩用例
tests/ut/op_kernel/test_batch_norm3_d.cpp               参数化 + fp16 路径
tests/ut/op_kernel/batch_norm3_d_data/gen_data.py       参数化多用例
tests/ut/op_kernel/batch_norm3_d_data/compare_data.py   补绝对误差断言（小改）
tests/ut/op_host/test_batch_norm3_d_infershape.cpp      新增
tests/ut/op_host/CMakeLists.txt                         挂载 infershape 测试
```

**小改/不动：**
```text
op_host/batch_norm3_d_def.cpp              不动（已与题面一致）
op_kernel/batch_norm3_d_tiling_key.h       不动（1bit schMode 足够）
op_kernel/batch_norm3_d.cpp                基本不动（删 bf16 相关仅限 tiling.cpp）
build.sh / CMakeLists.txt                  不动（baseline 阶段）
```

## 9. 实现顺序（每步编译 + 测试通过后再下一步）

```text
1. TilingData 重设计 + host tiling 重写 + infershape 修正   → op_host UT 通过
2. kernel fp32 路径（pass1/2/3 + 写三输出）                  → 现有 fp32 用例通过（全 1 数据 = 方差 0 场景）
3. kernel fp16 路径（cast 链路 + UB 预算复核）               → fp16 用例通过
4. 测试矩阵扩展（gen_data.py 参数化 + kernel UT 参数化 + 11 项用例）
5. 全量回归 + 记录 docs/correctness_baseline.md
```

## 10. 明确不做（本阶段）

```text
- 不做 S 维跨核切分 / workspace / SyncAll / 原子累加（C < 核数时并行度低可接受）
- 不做 sum+sumsq 单遍统计（正确性冻结后评估，需大均值用例验证）
- 不做 n 分组合并搬运（P2 优化）、双缓冲流水调优、ubFactor 调优
- 不做 msKPP 建模 / msProf（正确性通过后才开始）
- 不改 build.sh / def.cpp / 出包流程
```

## 11. 风险与对策（要点，详见两个 review 报告）

```text
int64 溢出（S 最大 4.4e12）        → host/device 全程 int64
灾难性抵消                          → 中心化两遍 + var clamp>=0
fp16 统计精度                       → 全程 fp32 计算域
尾块/非对齐                         → DataCopyPad + 真实 len
多核覆盖（C<核数、C 不整除）         → min(coreNum,C) + clamp 区间 + 空核 return
eps 属性缺省                        → host 判空兜底 1e-5
UT/平台环境参数不一致（64核/256KB vs 20核/192KB）→ tiling 参数化，期望值按 faker 重算
比对脚本对近 0 敏感                → 计算顺序与 golden 同构 + 绝对误差兜底断言
```
