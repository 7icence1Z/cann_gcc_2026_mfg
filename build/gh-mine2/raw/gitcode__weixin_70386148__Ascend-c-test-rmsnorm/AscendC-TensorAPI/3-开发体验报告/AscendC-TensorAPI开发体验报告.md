# Ascend C Tensor API 开发体验报告 — RMSNorm

> 交付件 3 / 3：算子开发体验报告
> 评测：Ascend950 算子编程语言横向对比｜算子：RMSNorm（带 rstd 输出）
> 语言：Ascend C Tensor API（Layout 代数 + experimental reg 矢量计算）｜最终成绩：精度 16/16，V5 101.84%
> 撰写日期：2026-09-18｜开发总耗时：约 12h（与 Basic 版持平）

---

## 0. 一页总览

| 维度（10 分制，与横评口径一致） | 评分 | 一句话 |
|------|------|--------|
| 环境准备 | 4.0 | CANN 直用零配置，但"源码仓 + 独立 CANN"组合撞上头文件混链深坑（官方样例同环境也编不过），`-iquote` 排障 1.5h |
| 资料样例 | 5.0 | 文档结构好、约束细；但关键处（pack 语义 / mem_bar 签名 / experimental 获取方式）与实现脱节，两处误导各吃半天 |
| 算子设计与实现 | 9.0 | Layout 代数把数据排布升级为类型系统，非对齐/tile 切分描述是已测语言中最干净；类型安全拦截多类错误 |
| 精度调试 | 4.0 | 2 个半天级深坑（pack 语义 / 列切分对齐静默失败）；无 VF printf；静默失败模式与 Basic 轮 100% 复现且无额外防护 |
| 算子调优 | 9.0 | 寄存器级控制力完整：48.31% → 101.84% 三轮调通，V4 129.95% 为已测语言最高；scalar 占比 0.046 优于官方 0.129 |
| 泛化性 | 9.0 | 16/16 免调优（含 4D / N=1 / M=1 超大 N 列切分） |
| **加权** | **6.9/10** | 性能可达性与设计表达力最优档；环境与文档的坑密度也是最高档 |

**一句话结论**：Tensor API 是一套"上限很高、但路标很少"的 API——Layout 代数确实把数据排布
描述从"指令参数"升级成了"类型系统"，这让非对齐搬运、tile 切分这类 Basic API 里的脏活变干净了；
但归约缺失迫使混用 C API，实验性头文件的版本管理近乎裸奔，两处文档误导各吃掉半天。最终性能
证明这条路线的天花板不低于官方 builtin（还反超 2%），代价是约一半时间花在"文档没写的语义"上。

---

## 1. 环境搭建（难度 ⭐⭐，耗时 ~1.5h）

理论上是零配置：与 Basic API 共用 bisheng + cmake（dav-3510），SOP 标"已验证"。实际撞上
本轮**最大的环境坑**：

**experimental 头文件混链**：Tensor API 的 reg 矢量计算（load/store/cast/operator）全部位于
`tensor_api/experimental/`，**只存在于 asc-devkit 源码仓**，CANN 9.2.0 安装包内没有。把 devkit
加进 `-I` 后报出一串风马牛不相及的错误（`Std` 未定义、`ASC_POSITION_EVEN` 未声明、
`std::remove_cvref_t` 缺失）。

- **定位过程**：bisheng `-E` 预处理 + line 标记追踪实际加载路径 → 发现 `tensor_api/tensor.h`
  加载自 `/usr/local/Ascend/cann-9.2.0/asc/include`（bisheng **内置 include 优先于用户 -I**），
  新旧两棵树靠同名 include guard"先到先得"地缝合 → 混链。探针头文件实验进一步确认
  quote 包含的"当前文件目录"优先级最高。
- **解法**：`-iquote` 引入 devkit（quote 包含优先于内置路径，而 devkit 头全部用 quote 包含，
  整树自洽解析）。三行 CMake 配置解决，但找出这三行花了 1.5h。
- **对照实验**：官方 07_tensor_api 的 add/cast 样例在本机同样编译失败（其 CI 假设 devkit
  已安装进 CANN）——**这不是我的用法问题，是"源码仓 + 独立 CANN"组合的系统性缺口**。

体验对比：Basic API 完全无此问题（SMOKE 40s 通过）；Tensor API 若 CANN 包内置 experimental
头文件则也无此问题。

## 2. 语言与 API 设计（上手 ⭐⭐⭐）

### 2.1 好的部分：Layout 代数是真进步

- **数据排布进类型系统**：`make_tensor(make_mem_ptr<location::ub, T>(offset), layout)` +
  `slice(coord, shape)` 让"UB 行距 aN、GM 行距 N、块长精确 N"这种非对齐布局成为一行声明式
  描述。对照 Basic 版为规避 DataCopyPad 多块 stride 语义歧义而退化成逐行拷贝（V3 用例），
  Tensor API 的 copy 单次多块搞定——**这是两轮实测中 Basic API 明确的痛点被 Tensor API 解决**。
- **寄存器计算的现代 C++ 表达**：`auto v = xf * rstdB; v = v * gf;` 运算符重载 + mask 随
  reg_tensor 携带，比 Basic 的 `Reg::Mul(dst, src1, src2, mask)` 指令式写法可读性好一档。
- **类型安全**：store 的 tensor/reg 类型一致性、cast 的编译期配置表错误，把好几个错误拦在
  编译期。

### 2.2 不好的部分：关键能力缺口与门禁

- **无归约**：Tensor API（含 experimental）没有任何跨 lane 归约接口；C API 的 UB 级 reduce
  在 950PR 上"不支持"。行归约是 RMSNorm 的核心，最后靠 `asc_reduce_sum`（C API reg 级）解决。
  官方 tensor_api.md 明示"Tensor API + C API 可混用"，这条官方逃生通道算设计了，但
  "主语言做不了自己算子的核心步骤"这个事实值得记录。
- **无 exp**：experimental 有 `log` 没有 `exp`（!），rsqrt 的官方算法 exp(-0.5·ln) 只能
  一半 Tensor API 一半 C API。
- **experimental 门禁**：需要 `CANN_ASC_USE_EXPERIMENTAL=ON` + 源码仓头文件，且文档自我
  声明"试验接口，后续版本可能调整"——生产可用性存疑。

## 3. 开发与调试（难度 ⭐⭐，两个半天级深坑）

按时间线（完整记录见 DEVLOG）：

| 坑 | 现象 | 定位手段 | 根因 | 耗时 |
|---|---|---|---|---|
| 混链（§1） | 十几条不相关编译错误 | -E 预处理追踪 + 探针 | bisheng 内置 include > 用户 -I | 1.5h |
| host 调 `__aicore__` 函数 | 不报错但返回 0 → launch 失败 107000 | printf blocks 值 | host/device 边界无强制 | 0.5h |
| **b16 输出通路** | fp32 全对、b16 的 y 全错（rstd 全对） | 受控微实验 + 输出位流逆向 | **文档 cast+pack 配对表误导**：pack 在 b16 寄存器上是 b16→b8 压缩；官方 cast 样例实际用 deinterleave+direct | 1.5h |
| **列切分 MTE 对齐** | S7 输出全 0，kernel 正常完成 | 调小 UB 池强制小用例复现 | 三个标量槽 4 mod 32 ≠ 0 → MTE3 静默死亡 | 1h |
| 三段流水串行 | V5 只有 48%（duration=2×aiv_time） | PipeUtilization + 按序 duration 直方图 | 主循环无预取 + lock 阻塞标量线程 | 1h |
| 共享机器干扰 | 同 kernel 双峰 55/106us、巨尾 549ms | ps 抓共存活进程 + 双设备对照（device1 上 857us！） | 多租户挤占带宽 | 1h |

**调试手段复盘**：Basic 轮的三板斧（受控微实验 / 位流逆向 / 最小复现）继续有效，本轮全部
命中；新增第四板斧"预处理追踪 + 探针头文件"专治 include 混链。VF 内无 printf 可用
（`__aicore__` 下 `printf` 无匹配函数），DEVLOG 提到的"SIMD VF 内 printf"特性在本环境不可用。

**静默失败模式与 Basic 轮 100% 复现**：地址失配不报错、流水死亡、输出全零、kernel "正常"完成。
这类问题在 Tensor API 上没有任何额外防护（debug_check 只查坐标不查地址对齐）。

## 4. 性能优化历程（48.31% → 101.84%，三轮）

1. **诊断结构**：PipeUtilization 显示 `vec_ratio 0.936` 但 duration 是 aiv_time 的 2×——
   三段流水串行。软件流水化（预取 it+1，与 Basic 版 ProcessMain 同构）后仍 91.89%。
2. **诊断真相之一是环境**：双峰直方图 + 进程对照实锤多租户干扰；干净窗口 ~92%。
3. **指令数削减**（vec 0.936 = 1 op/cycle 吞吐打满 → 只有减指令一条路）：rstd 链向量化
   （R 行一次算完）、mem_bar 从每行到每 tile、掩码预计算 → ~96.6%。
4. **结构级大招——bf16 融合 pass2**：定量分析 bf16 容差（2e-2）vs 全 bf16 链路误差（~0.6%）
   后，把缩放 pass 全链 bf16 化（免 unpack/cast/deinterleave，每 128 元素 16 op → 5 op）；
   fp16（容差 1e-3）同方案越界，按 dtype 分支保留 fp32 域。R 扫描发现融合后最优 tile 反而
   变小（R=5）→ **101.84%**，V4 同步受益至 **129.95%**。
5. **最终画像与官方同构**：MTE2 瓶颈（0.88 vs 官方 0.93），scalar 占比 0.046 优于官方 0.129。

值得横向对比的是：**PyPTO 轮"bf16 输出方向的寄存器打包通路无解"**，在 Tensor API 上同样
存在这个坑的变体（pack 语义误导），但 Tensor API 有 deinterleave 这条官方范式可走，最终
打通了输出方向——这也是它性能上限高于 PyPTO（52%）的关键差异之一。

## 5. 文档质量（⭐⭐⭐ 弱项明显）

- **好的**：约束写得细（对齐、步长、掩码语义、位宽配对表结构齐全）；产品支持表逐接口标注。
- **坏的（各吃掉半天）**：
  1. cast/store 配对表说"宽→窄配 pack"，实际 pack 在 b16 寄存器上是 b16→b8 压缩——
     官方样例（cast.asc）用的是 deinterleave+direct，**文档与样例打架时只能靠试错仲裁**；
  2. `asc_mem_bar` 文档签名是 `MEM_TYPE` 枚举值传参，实际是 integral_constant 模板值
     （`asc_mem_bar(VST_VLD)`），报错信息才看得出；
  3. experimental 头文件的获取方式（装进 CANN vs 源码仓 -iquote）完全没有说明。
- **最好的老师依然是官方实现源码 + 官方样例**，与 Basic 轮结论一致。

## 6. 与其它语言的横向印象（基于本轮 + 前几轮）

| | AscendC-Basic | **AscendC-Tensor** | PyPTO | (参考)官方 builtin |
|---|---|---|---|---|
| 达标成绩 | 101.02% | **101.84%** | ~52% | 100% |
| 开发耗时 | ~12h | **~12h** | (见彼轮) | — |
| 最大的坑 | Reg API 5 深坑 | **头文件混链 + pack 语义** | wheel 头文件失配 | — |
| 表达力 | 指令式，控制力最强 | **类型化 Layout，最干净的非对齐描述** | 张量级，最易写 | — |

- Tensor API 与 Basic API 最终殊途同归（都到 101%+，都靠"数据尽量待在寄存器"）：Tensor API
  的优势是 Layout 代数带来的排布表达力和略好的可读性；劣势是 experimental 生态不成熟、
  归约缺口、文档可靠性略低。
- 两轮 AscendC 的"静默失败模式"完全同构——这是工具链层面的共性，换 API 层不解决。

## 7. 改进建议（写给 Tensor API 团队）

1. CANN 安装包内置 experimental 头文件，或在文档显著位置给出源码仓 `-iquote` 集成方案
   （当前连官方样例都无法在"源码仓 + 独立 CANN"环境编译）
2. 补齐归约（哪怕 experimental 的 `reduce_sum`）与 exp——RMSNorm/Softmax/LayerNorm 类算子
   的刚需
3. 修正 cast/store 配对表：明确 pack 是"按源元素位宽的 2 倍压缩"，宽→窄输出给出
   deinterleave 范式的配对行
4. MTE 地址失配给运行时告警（当前静默杀死流水线且无任何输出）
5. `asc_mem_bar` 等接口的文档签名与实际模板形式对齐
6. VF 内 printf 调试能力随 CANN 版本说明可用性（DEVLOG 宣称的能力在本环境不可用）

---

## 附：成绩单

- 精度：V1–V6 **6/6**，S1–S10 **10/10**（免调优；含 4D/非对齐/N=1/M=1 超大 N 全部泛化用例）
- 性能：V5 主判定 **101.84%**（51.16us vs builtin 52.10us，5 组配对中位数）；V4 decode **129.95%**
- 管线：scalar_ratio 0.046（官方 0.129），MTE2 瓶颈结构与官方对齐
- 六维评分（10 分制）：环境 4.0 / 资料 5.0 / 设计 9.0 / 调试 4.0 / 调优 9.0 / 泛化 9.0（加权 6.9/10）
- 耗时：~12h（环境 1.5h / 调研 3h / 编码+精度 4h / 性能 3h / 工具链 0.5h）
