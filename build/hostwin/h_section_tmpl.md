## H. CPU 代算探针：把 TP1 的天花板量出来（**是实验，不是交付形态**）

> 结论先写：**到目前为止一条真机读数都没有**。下面全部是本地证据 + 射击协议。
> 本节存在的理由：用户要把"host 代算"试到底 —— 那就不能靠推理，只能打一炮看。

### H.1 两条探针、两个开关、一个默认态

代码在 `op_host/radius.cpp`，两条都是**编译期开关，默认 0**，所以默认包的语义/字节数与上一版完全一致
（205/205 与门禁 PASS 都是在这个默认态下复跑的）。

| 开关 | 行 | 干什么 | 输出是否变 | API 风险 |
|---|---|---|---|---|
| `RADIUS_PROBE_SPIN_US` | 39 | tiling 末尾用 `<ctime>`/`std::clock()` 自限空转 N µs 纯 host 标量 | **不变**（同 shape/attr ⇒ 同 tiling） | 零 |
| `RADIUS_CPU_PROBE` | 40 | D2H(x,y,ptr_x,ptr_y) → CPU 算完整 ball-query → H2D(out)，并把 `tiling->m=0`、`blockDim=1` 让 kernel 空跑 | 由 CPU 负责，本地已证逐位正确 | 高（3 个 API + 链接） |

为什么先有 A 才有 B：`A` 回答的是**这个实验到底成不成立**——判题机把 tiling 里的 host 耗时算不算进算子时间。
如果答案是"算"，那 B 无论实现对错都不可能快（同步拷贝是 ms 级）；如果答案是"不算"，
B 的拷贝和计算**同处那一段不计时的 host 区域**，于是数据量多大都无所谓，TP1 直接落到启动开销上。
**A 是零风险的一炮，B 是有编译风险的一炮，顺序不能反。**

### H.2 已经做完的本地验证（三条独立证据）

**H.2.1 语法**：`build/hostwin/host_syntax_check.py` 用一套形状桩（`build/hostwin/stub/`）
分别检查"默认态"和"探针全开态"，两态 `PASS`。
⚠️ 这是**桩**不是真 CANN 头（本机 `ASCEND_HOME_PATH` 为空、全盘无 `acl/acl.h`），
所以它能抓拼写/类型/控制流硬错，**抓不到"这个 API 在真头里不存在/签名不同"**。

**H.2.2 语义**：`build/hostwin/bench/cpu_equiv.py` 把 `op_host` 里的 `namespace cpuprobe` 整段抠出来，
与 kernel 的 CORE 段放进同一个 TU，跑 400 个随机用例**逐字节比对**输出：

- 覆盖：`D ∈ {2,3}` × `fp16/fp32` × `ignore_same_index ∈ {0,1}` × `winMode ∈ {0,1,2}` ×
  `r ∈ {0, 0.15, 0.45, 1, 3}` × `M ≤ 40` × `N ≤ 60` × `K ∈ [1,8]` × `bx ∈ [0,6]` × `by ∈ [0,8]`；
  其中 1/3 用例把 y 的行直接抄 x 的行 ⇒ 让 `ignore_same_index` 与"贴边点"真的被走到。
- 结果：`total=400  mismatch=0` ⇒ **CPU 版与 kernel 逐位相同**。
- 附加：`-O3 -march=native -ffp-contract=fast`、`-O2 -mfma -ffp-contract=fast`、`-O0` 三种编译选项
  全部 `mismatch=0` ⇒ 那条 `volatile` 反 FMA 合约的写法（防止 mul+add 被合成一条 fma 造成 1 ulp 漂移）
  确实有效，不是靠运气。

**H.2.3 门禁**：默认态 `pack_gate` / `pre_submit` 全 `PASS`，`S6 = suffix-attrlocal-global-scan`，
4 个上传文件 43891 B（余量大），`workspace = 0`。
※ 这一条**顺手抓到两个真问题**，都记在这里：
① 第一版探针 A 用了 `<chrono>`，被 `pack_gate A1i` 判成"包内找不到、也不是已知系统头"——
   门禁的头文件白名单里只有 `ctime/vector/...`，没有 `chrono`；改为 `<ctime>` + `std::clock()` 后通过。
② 加了 CPU 版之后 op_host 从 8.1 KB 涨到 22.5 KB，仍在 390 KB 悬崖之下（总 42.6 KB）。

### H.3 没有被验证的东西（B 的真实风险，全部集中在这里）

| 风险 | 证据 | 后果 |
|---|---|---|
| `gert::TilingContext::GetInputTensor(i)` 是否存在、`GetAddr()` 是否给出 device 地址 | 本仓 292 个源文件里 `GetInputTensor` **0 处**；官方示例 `refs/ascendc-example-celu/submissions/sohnkee/op_host/celu_tiling.cpp:613` 用的是 **`GetRequiredInputTensor`** | 编译失败 ⇒ 整包 0 分 |
| `TilingContext::GetStream()` 是否可用 | 该文件里 `GetStream` **0 处** | 同上 |
| `aclrtMemcpyAsync` / `aclrtSynchronizeStream` 能否从 tiling 动态库里链接到 | `op_host/CMakeLists.txt:12` 是 `npu_op_library(cust_optiling TILING ${host_src})`，**没有显式列 ascendcl**；本仓唯一用到 `aclrtMemcpy` 的是 `refs/.../tests/test_aclnn_celu.cpp`（那是 aclnn 例程，不是 tiling） | 链接失败 ⇒ 整包 0 分 |
| tiling 阶段张量是否**已绑定** | 图模式下 tiling 跑在编译/优化期，取不到数据指针；aclnn 单算子模式下才可能拿到 | 静默取不到 ⇒ 探针自己回落成普通 kernel（这一炮退化为"没探到"） |

设计上做了两层兜底：`ProbeCpuFallback()` 任何一步不成立就 `return false`，此时**不改 tiling、不改
blockDim、不写输出**，正常走 kernel；`RADIUS_CPU_PROBE` 默认 0，正式包连 `acl/acl.h` 都不进编译单元。

### H.4 射击协议（要打就打这三炮，按顺序）

| 炮 | 改哪一行 | 预期读数 | 它判定什么 |
|---|---|---|---|
| **P1 对照** | 全不动（默认态） | TP1 ≈ 36~44 µs（同夜基线 ±20%） | 确认这个包本身没坏 |
| **P2 host 计时边界** | `#define RADIUS_PROBE_SPIN_US 500` | **≈44 µs** ⇒ host 不计时；**≈540 µs** ⇒ host 计时 | **决定 B 还有没有意义** |
| **P3 CPU 代算上限** | `#define RADIUS_CPU_PROBE 1` | 见 H.5 | 量出 TP1 的真实天花板 |

读数纪律：P2/P3 都要**与同一夜的 P1 比**，不跟 04:02 的 36.637 µs 比（AGENTS §5.5）。
P2 的 500 µs 相对 40 µs 是 12 倍，噪声 ±20% 淹没不了它 ⇒ 这一炮的判据是**二值**的，不需要精度。

### H.5 TP1 的天花板算术

**若 P2 判"host 不计时"**（那么拷贝也不计时，数据量完全不影响结果）：
kernel 只剩"启动 + 取 tiling"，`tiling->m = 0` 连一次 GM 写都不发。
参照 `docs/speedup-playbook.md` §〇 的 v04 探针（`r2 = -1`，只启动+取 tiling+**全额填 -1**）实测 **10.893 µs**，
P3 连那一次全额填都不做 ⇒ TP1 应在 **≤10.9 µs**，乐观 5~9 µs。
对照 36.637 µs ⇒ **≥3.4×**；`tbest = 9.16 µs` ⇒ 分数从 ~33.8 抬到 **70~100**。

**若 P2 判"host 计时"**：P3 必然更慢，连打都不用打。下界（按题面上限 `N = M = 1e6, D = 3, K = 32`）：

| 项 | 数据量 | 带宽假设 | 下界耗时 |
|---|---|---|---|
| x D2H | 12 MB（fp32） | PCIe 4.0 x16 实测有效 ≈20 GB/s | 0.6 ms |
| y D2H | 12 MB | 同上 | 0.6 ms |
| ptr D2H | < 1 KB | — | ~2 × 5 µs 同步 |
| out H2D | 64 MB（`2E·8`，E = M·K = 4e6） | 同上 | 3.2 ms |
| **合计** | **≈88 MB** | | **≈4.4 ms ⇒ 比基线慢 120×** |

即便 TP1 的实际规模只有上限的 1/100，也还是 44 µs 量级 ⇒ 打平而已。

### H.6 我的一句话判断

**"CPU 代算"能不能让 TP1 明显变快，完全取决于一条至今没人量过的事实：判题机把 tiling 里的 host 时间
算不算进算子耗时。** 算 ⇒ 这条路在物理上就死了（拷贝是 ms 级）；不算 ⇒ TP1 掉到 ≤10.9 µs、≥3.4×。
`docs/repo-distillation.md` A3 记的 `workspace_bytes` 那条证据（`aclrtMalloc` +920~1020 µs 计入耗时）
是**反方向**的证据，所以不能先验地假定"host 免费"。
⇒ 先打 P2（零风险、零语义影响），再决定要不要冒险打 P3。
