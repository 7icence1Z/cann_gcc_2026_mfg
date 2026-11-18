# CPU UT（tikicpulib）—— 2026-11-18 23:2x–23:5x 建成并跑通

> ## 🛑 状态（2026-11-19 00:1x）：**实例已关机，UT 暂停**
> 用户 11-18 23:5x「真机我也关了」⇒ CANNLab CPU 实例已停，**核时表已停**；
> `/mnt/workspace/radius_ut/` 与 `/home` 都还在盘上，下次开机直接能用。
> **重启要花核时，由用户决定 —— 不要自作主张开机。**
>
> **它的价值没变**：这是目前唯一能在本地看见 `if (a.seg)` 与 `if (probe)` 两条分支的仪器
> （`tools/radius_hostsim.py` 两者都看不见，见 [`AGENTS.md`](../../../AGENTS.md) 17:1x 块 ①）。
> 悬而未决的那条 —— `AGENTS.md` 🆕 块 §二：**`yb = py[b]` 到底是不是题面的 `ptr` 偏移量、`py[0]` 是不是 0**
> —— 只能靠它钉死。它一旦恢复，那三个出口（`py[0] ≠ 0` / `seg` 其实关着 / `py` 不是题面的 `ptr`）
> 可以在**不发炮**的情况下逐个排掉。
>
> 恢复步骤：`build/remote/launch_cannlab.ps1` → 控制台点开 CPU 实例 → `bash /mnt/workspace/radius_ut/run.sh`。

> 一句话：**真 kernel 现在能在 CPU 实例上跑，整块 `out` 能读回来。** 92 炮黑盒判题第一次有了"显微镜"。

## 1. 它是什么

CANNLab CPU 实例（`DevEnvC_cpu90`，aarch64 16 vCPU）上，用 `tikicpulib` 把 `op_kernel/radius.cpp`
**原样**编成 x86/arm 本地程序，跑 `ICPU_RUN_KF(radius<float>, bn, ...)`，然后直接读 GM 里的 `out[2, m*k]`。

产物在实例上：`/mnt/workspace/radius_ut/`；本地副本：`build/remote/ut/`。

| 文件 | 作用 |
|---|---|
| `main.cpp` | UT 驱动：造输入（确定性 LCG，坐标取 `[0,16)` 整数 ⇒ `d2` 精确）、填 `RadiusTilingData`、`GmAlloc`、`out` 预填哨兵 `7777`、`ICPU_RUN_KF`、落盘 |
| `CMakeLists.txt` | `find_package(tikicpulib REQUIRED)` + `tikicpulib::Ascend910B3` |
| `tiling_key_radius.h` | **桩**：真实头依赖 host 侧 `ascendc/host_api/tiling/template_argument.h`，CPU UT 不需要 register tiling key |
| `cases.txt` | 18 条用例：`tag bn bx by n m d k r seed ign` |
| `run.sh` | 拷当前变体 kernel → cmake → 跑矩阵 → 落 `out/<tag>.{in,out}.txt` |

本地驱动：`build/remote/cdp.mjs pushb64|raw|fetch`；分析：`an1.py`（bn 不变性 + 槽统计）、`an2.py`（对拍 69 格）、`an3.py`（`row0` 值域普查）。

## 2. 编不过的那个点（唯一一个）

`GET_TILING_DATA_WITH_STRUCT` **不在** tikicpulib 头集里（它是 NPU 侧宏）。补丁写在 `main.cpp`（`#ifndef` 包着）：
把 host 传进来的 tiling GM buffer 原样 `memcpy` 成同名结构体，语义等价。**只影响 UT，不影响提交包**。

其它全都直接编过：`kernel_operator.h`、`GmAlloc`、`SetKernelMode(KernelMode::AIV_MODE)`、
`ICPU_SET_TILING_KEY`、`ICPU_RUN_KF`、`REGISTER_TILING_DEFAULT`。

## 3. 实测结论（18 条用例 0 失败）

1. **多核是真 fork**：`ICPU_RUN_KF` 每个 block 一个子进程（日志里 `[SUCCESS][CORE_k][pid …] exit success!`），
   `bn` 最大跑到 **40**。⇒ 本机的多核语义不是"模拟单核串行"。
2. **`bn` 不变性成立（6 组、18 条）**：同输入下 `bn ∈ {1,2,3,5,8,16,20,40}` 的输出**逐槽全等**。
   ⇒ `q0 = m*bid/bn` 的划分没有漏槽/重槽/竞态；`v273` 那类"共享行"在语义层面不影响 `out`。
   （注：`v273` 的反例条件 `(m,k,bn)=(40,4,40)` 我这轮没跑，只跑了 `(20,4,40)`。）
3. **每个槽都被写**：18 条用例全部 `written == E`，**没有一格留在哨兵 7777**。
   ⇒ "覆盖不足"不可能是"没写"，只可能是"写错"。
4. **`-1` 成对**：所有用例里 `#{row1 == -1} == #{row0 == -1}` ⇒ 本 kernel 的填充恒为 `(-1,-1)`（与题面 L269 一致）。
5. **对拍 69 格**（`an2.py`）：
   - `bx == by` 的用例（`sb1x1`、`m3x2`、`big`、`k8`、`ign`、`d3`）**全部与 `wrap-attrlocal-global-scan` 逐元素全等**，
     即"我们以为 v218 实现的东西，真 kernel 确实实现了"。这是第一次**端到端自证**（以前只有本地 hostsim）。
   - `k8_bn4`（`r=3`、`k=8`、E=160，绝大多数查询邻居数 > K，**能分辨顺序**）只匹配 3 个 `wrap-*` 格；
     `suffix-*` 差 6 元素、`wrap-attrlocal-global-scan-lt` 差 5 元素 ⇒ 这些轴在真机上确实被区分开了。
   - `bx=1, by=2`（`x1y2`）**不一致**：匹配的是 `beyond-clamp-last` / `wrap-pxbatch-global-scan` /
     `closed-pxbatch-global-scan`，而 `full-*` 差 20 元素 ⇒ §8.5 那条"`seg=(bx>1)` 在 `by>1` 时关掉批逻辑"**在真 kernel 上复现了**。
     但这是 `bx≠by` 才触发的，用例 2 的 `bx₂,by₂ ≥ 2`（且本地 519/519 `bx==by`）⇒ **对判题零分影响**，不要再为它花炮。
6. **`row0` 值域普查**（`an3.py`）：69 格里**只有 1 格**（`wrap-attrlocal-global-scan-localslot`）
   写出 `row0 ∉ {i, -1, i-py[b]}`。⇒ 整个语义矩阵在**"槽位布局"**这条轴上几乎是空的（69 格里 1 格）。

## 4. 它做不到的（别高估）

- **它只跑我们的代码，永远跑不到 golden。** 对"golden 到底怎么写"这个问题提供**零**直接信息。
- 判题机的真实 shape / `m` / `K` / `E` 仍然未知；我只能造"像"的输入。
- `bx≠by` 那条不一致能复现、但**不能判定谁对**（参考实现和 kernel 都可能是错的一方）。
- 4 KB 左右的 `fetch` 截断是硬限制 ⇒ 大产物必须分片读。

## 5. 下一轮可以怎么用它（零额度）

1. **任何新内核先在这儿对拍 69 格**，再发炮。省下的是 10 分钟 + 1 次额度/错误。
2. 造一条 `(m,k,bn)=(40,4,40)` 的用例，复跑 `v273` 的共享行反例条件（AGENTS §0.4 说真反例只在那儿）。
3. 把"锚点尺"（`v255`–`v271`）在 CPU 上重演一遍，看**标记区到底落在哪些槽上**——
   那些炮的窗口是按"查询"算的，而槽布局假设（`slot = i*K+c`）从未在真 kernel 上验证过。
4. `an3` 那条线索：矩阵只有 1 格碰"槽位布局"。如果要开这一轴，先在 CPU 上把布局候选两两区分开，
   再决定花不花炮——**这正是 92 炮一直没碰的那条轴**。
