# DEVLOG — Ascend C Tensor API RMSNorm 开发日志

> 项目：Ascend950 算子编程语言横向对比 — RMSNorm × Ascend C Tensor API
> 环境：CANN 9.2.0 / bisheng (dav-3510) / Ascend950PR_9589 ×2 / Ubuntu 22.04 / vecLen=256B / UB=248KB
> 最终状态：精度 16/16 PASS（V1–V6 + S1–S10）；性能 V5 **101.84%** ≥ 95% 达标，V4 decode **129.95%**

---

## 2026-09-17（全天）

### 1. 调研与设计（约 3h）

- **评测口径**：与 Basic/Triton/PyPTO 轮完全同协议（gen_data/golden/容差/msprof 配对采集）。
- **API 能力核查关键结论**（本地 asc-devkit 文档 + CANN 安装目录源码为准）：
  - Tensor API（含 experimental reg 矢量计算）**无任何跨 lane 归约接口**；C API 的 UB 级 reduce
    （asc_repeat/datablock/pair_reduce_sum）950PR **明确不支持** → 唯一出路是 C API
    `reg_compute/reg_reduce/asc_reduce_sum`（950PR 支持，二叉树归约，结果落 lane0）
  - tensor_api.md 明示"同一核函数可组合 Tensor API 与 C API" → 纯度决策：Tensor API 为主体，
    仅混 3 个 C API 调用（asc_reduce_sum / asc_exp / asc_mem_bar），不引入任何 Basic API
  - rsqrt 无现成接口：exp(-0.5·ln(x))，log 用 Tensor API、exp 用 C API（官方 impl 同款算法）
  - copy 约束：GM 源 1B 对齐 / UB 侧 32B 对齐 + 步长 32B 整倍数 → 非对齐 N 由 UB 行距
    aN=⌈N/64⌉×64 承接，块长精确 N（对照 Basic 版的 DataCopyPad 逐行拷贝是简化）
  - `store<store_1st>` 仅写首元素（4B 对齐）— rstd 落盘完美匹配
- **参考实现勘察**：官方 950 impl（rmsnorm_3510_impl.h）= 垂直累加 + Reg::ReduceSum +
  BRC 广播 + exp/ln + PACK 存回；Tensor API 无对应 reduce → 该环节换 C API，其余逐环映射。
  07_tensor_api 样例（add/copy_in）提供 VF 寄存器计算 + lock/unlock 流水骨架。
- **设计**：主路径（R 行 tile 双缓冲 ping-pong，gamma 常驻）+ 列切分路（64 块列分片，
  GM partials + 核间屏障 + 各块冗余汇总）；寄存器垂直累加每 64 repeat 段末归约控活期。

### 2. 工程搭建与编译排障（约 1.5h）

- **环境问题 E1：devkit 实验头文件链失配（最重的环境坑）**
  - 现象：`tensor_api/experimental/vector_compute.h` 在 CANN 9.2.0 安装目录中不存在（只在
    asc-devkit 仓内有），普通 `-I` 引入 devkit 后报 `Std` 未定义 / `ASC_POSITION_EVEN` 未声明等。
  - 定位手段：bisheng -E 预处理 + `# line` 标记追踪实际加载路径；探针头文件实验。
  - 根因：**bisheng 内置 include（`/usr/local/Ascend/cann-9.2.0/asc/include`）优先于用户 -I**，
    导致 devkit 实验头（新版）与 CANN 9.2.0 核心头（旧版）混链——同名 guard 先占者胜。
    探针还证明：quote 包含的"当前文件目录"优先级最高。
  - 解决：CMake 用 **`-iquote`** 引入 devkit include/ 与仓根（quote 包含优先于内置路径，
    devkit 头内部全部使用 quote 包含 → 整树自洽解析）。官方样例自身用普通 cmake 也编不过
    （其 CI 假设 devkit 已安装进 CANN），说明这是本机"源码仓 + 独立 CANN"组合的固有坑。
- 编译错误依次修复：`__global__` 互相调用（内核实现改 `__aicore__ inline`）、host 调
  `__aicore__` 函数返回垃圾（PickNumBlocks 曾返回 0 → launch 失败 ret 107000；host 侧镜像
  一份纯 host 预算函数）、`asc_mem_bar(MEM_TYPE::VST_VLD)` 实为模板值形式（改
  `asc_mem_bar(VST_VLD)`）、constexpr 辅助函数需 `__aicore__` 标记、PartialSumVF 漏 using。
- 一次编译通过后：fp32 全对、b16 的 y 全错（rstd 全对）。

### 3. 精度调试（约 2h）

- **Bug-A：b16 输出通路（最大正确性坑）**
  - 现象：fp32 路径完美（5.8e-8）；fp16/bf16 的 rstd 全对但 y 全错——偶数位≈0、奇数位乱值，
    换 cast_layout zero/one 均不对（one 时输出位模式 [XX00]）。
  - 定位手段：受控微实验（x/gamma=arange 逐组实验）+ 输出位流逆向分析。
  - 根因：**`store<pack>` 在 b16 寄存器上的语义是 b16→b8 压缩（"2 倍压缩"按元素位宽）**，
    而非文档配对表暗示的 b32→b16。cast.md 的"宽→窄配 pack"表述对此编译器版本有误导。
  - 解决：照官方 cast 样例（examples/.../reg_vector_compute/cast/cast.asc:86-90）的范式：
    `cast<b16>(v)`（值落偶数槽）→ `deinterleave(yb, yb).first`（偶数槽紧凑化）→
    `update_mask<b16>(elems)` → **direct store**。修复后 fp16 一次全对。
  - 关联印证：PyPTO 轮"bf16 输出方向的寄存器打包通路无解"——同一类坑跨语言复现。
- **Bug-B：列切分路 MTE 源地址未 32B 对齐（静默失败）**
  - 现象：S7(1×45056) y/rstd 全 0（GM 从未写入），kernel 正常完成不报错。
  - 定位手段：临时调小 UB_POOL_BYTES=8KB 强制小用例走列切分路复现（1×1024 fp16），
    代码审查发现 offTot/offRstd/offPOut 三个标量槽未做 32B 对齐。
  - 根因：partial（Phase A MTE3 搬出）与 rstd（block0 MTE3 搬出）的 UB 源地址 4 mod 32 ≠ 0，
    违反"UB→GM 源 32B 对齐"约束 → MTE3 流水静默死亡，后续 y 搬出也一并丢失。
  - 解决：所有参与 MTE 搬运的区域一律 AlignUp32（VF 内 store_1st 仅需 4B，可放宽）。
- 修复后：**V1–V6 6/6 + S1–S10 10/10 = 16/16 PASS**（V4 y bit-exact，rstd 误差 1e-7 量级）。

### 4. 性能调优（约 3h，三轮迭代 48.31% → 101.84%）

- **轮次 0（初版）**：V5 = 48.31%。PipeUtilization 诊断：`vec_ratio 0.936` 但 Task Duration
  ≈ 2× aiv_time → 三段流水（MTE2→V→MTE3）逐 tile 完全串行。
  - 根因 1（结构）：主循环无预取，lock 阻塞标量线程直到当前 tile 的 MTE2/V 完成 → 改为
    「预取 it+1 → Compute(it) → CopyOut(it)」软件流水（与 Basic 版 ProcessMain 同构）。
  - 根因 2（环境，重要）：**共享机器多租户干扰**——另一用户在 device 0 跑 rms_norm 性能战役、
    x00952168 占用 device 1（实测 device 1 上同 kernel 857us！）。安静窗口 55.6~57.1us 稳定，
    干扰窗口 106us/巨尾 497us~14.7ms。诊断手段：按发射顺序 dump 100 次 duration（双峰直方图）
    + ps 抓共存活进程 + 双设备对照实验。**同会话配对中位数协议（PERF_REPS=5）被证明必要**。
- **轮次 1（指令数削减）**：V5 ≈ 53.7us。
  - gamma 预转 fp32 常驻（省 pass2 每 chunk unpack+cast）；rstd 链向量化（R 行 sum 一次载入、
    6 op 算完全部行，替代每行 6 op）；mem_bar 从每行 1 次降为每 tile 2 次；b16 输出掩码预计算。
  - 期间发现 vec_ratio 仍 ~0.93 且 1 op/cycle 吞吐打满 → **纯指令数瓶颈**，只有减指令一条路。
- **轮次 2（结构级：bf16 融合 pass2，决定性）**：V5 = 51.16us（101.84%），V4 = 3.71us（129.95%）。
  - 洞察：bf16 容差（atol/rtol 2e-2）足够宽 → pass2 缩放链路全 bf16 化：x/γ 直载 b16
    （免 unpack+cast）、rstd 以 bf16 广播、bf16 乘法 128 lane/op、结果直存（免 cast-back +
    deinterleave）。每 128 元素从 16 op 降到 5 op。
  - 精度代价（如实记录）：bf16 用例 y atol 从 ~0.03 升到 ~0.06（两次额外舍入 + rstd bf16 化），
    余量仍有 3~4 倍；rstd 输出不受影响（fp32 域计算）。
  - fp16 不走此路（容差 1e-3，链路误差 ~1.5e-3 越界）——按 dtype 分支。
  - R 扫描：融合后 V 变短 → MTE2 遮蔽成为新约束，**R=5 最优**（5<6<7，与"更大 tile 更好"的
    直觉相反），R_DEFAULT=5。
- **最终管线画像**（与 builtin 同构）：ascenc vec 0.568 / mte2 0.882 / scalar 0.046
  vs builtin vec 0.618 / mte2 0.925 / scalar 0.129——scalar 占比优于官方。

### 5. 正式成绩（PERF_REPS=5 配对中位数，msprof op，warmup10+100）

| 用例 | Ascend C Tensor API | BuiltIn | 比值 | 判定 |
|---|---|---|---|---|
| V5 (8192,4096) bf16 主用例 | 51.16us / 2624 GB/s | 52.10us / 2577 GB/s | **101.84%** | ✅ ≥95% |
| V4 (1,22528) bf16 decode 对照 | 3.71us | 4.82us | **129.95%** | 反超 |

精度：V1–V6 6/6 + S1–S10 10/10 = 16/16 PASS（bf16 融合后余量 3~4 倍，rstd 1e-7 量级）。

### 6. 耗时汇总（供六维评分）

| 阶段 | 耗时 | 备注 |
|---|---|---|
| 环境 | ~1.5h | **-iquote 头文件混链排障**（官方样例同环境亦无法编译） |
| 调研+设计 | ~3h | API 能力核查（无 reduce → C API 混用边界）、官方 impl/样例勘察 |
| 编码+精度 | ~4h | 含 2 个深坑（b16 输出 pack 语义、列切分 MTE 对齐静默失败） |
| 性能调优 | ~3h | 三轮：流水重构 → 指令削减 → bf16 融合；外加共享机器干扰诊断 ~1h |
| 测试工具链 | ~0.5h | 复用 Basic 版三件套（仅改 kernel 名过滤） |
| **合计** | **~12h** | 与 Basic 版持平 |

### 7. 经验沉淀（写报告用）

1. **`-iquote` 是源码仓头文件与独立 CANN 共存的钥匙**：bisheng 内置 include 压过用户 -I，
   混链报错五花八门（Std/枚举未定义），根因唯一。官方样例在此组合下自身也编不过。
2. **文档配对表 vs 样例代码冲突时以样例为准**：cast+pack 的文档表按 pack 写，官方 cast 样例
   实际用 deinterleave+direct；两者行为完全不同（pack 是按元素位宽的 2 倍压缩）。
3. **静默失败模式与 Basic 轮完全复现**：MTE 地址失配不报错、流水死亡、输出全零。三板斧
   （受控微实验 / 位流逆向 / 最小复现）依然是唯一有效手段。
4. **host/device 函数边界比想象严格**：`__aicore__` 函数被 host 调用不报错但返回垃圾
   （blocks=0 → launch 失败），需要人为保持公式镜像。
5. **精度换性能的决策要有容差依据**：bf16 融合 pass2 建立在"2e-2 容差 vs 0.6% 链路误差"
   的定量分析上；fp16（1e-3）同方案越界故分支处理——这类决策应写进体验报告。
6. **共享机器的性能测量，协议即生命**：双峰/巨尾由共存活进程造成；PERF_REPS=5 配对中位数
   + 安静窗口探测 + 双设备对照是三道防线。
