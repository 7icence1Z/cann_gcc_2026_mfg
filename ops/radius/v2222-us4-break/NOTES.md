# v2222-us4-break —— µs 四格破壁包（c1/c2/c7/c8 薄路径专用）

**sid = 未发**（本机无 NPU/CANN，一切时间结论均为 `[UNVERIFIED]`）

## 0. 血统

| 项 | 值 |
|---|---|
| 父包 | `ops/radius/v2220-harvest-pack/`（其自身 `sid = 未发`） |
| 父包 kernel md5 | `28C203287BA990AF8920E310955613A3`（338 673 B） |
| 父包 host md5 | `3A9117F4CBEC71B55C9DC38203ABCD38`（22 801 B）—— 与 `v2202-c5-cidfold` **逐字节相同** |
| 本包 kernel md5 | `0DB625F5ED1F4DAC441F76DE8E788ECA`（338 596 B，**−77 B**） |
| 本包 host md5 | `3A9117F4CBEC71B55C9DC38203ABCD38`（**未改**） |
| 本包 tiling_key md5 | `08E4ACADC1FC82B6A16094C03F592F48`（3 607 B，+177 B） |
| 4 文件总字节 | **366 566 B**（上限 390 000，余 23 434） |
| 生成器 | `build/v2222_make.py`（幂等，`newline='\n'`） |

## 1. 唯一变量（逐条到行）

### H1 `tiling_key_radius.h` ×3：`ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY)`

三处 `ASCENDC_TPL_ARGS_SEL(...)` 的**最后一个参数**各加一行。依据 `AGENTS.md §4(a)`：
一旦给某个 key 设 kernel type，**所有** key 都必须被覆盖，否则算子编译报错 ⇒ 三支全配。

- 为什么不是"只配 µs 支"：§4(a) 明写"只为某几个 key 设置"会**编译报错** ⇒ 单变量在这里物理上做不到，
  所以这是"必须三条一起"的复合，`AGENTS` 手接口径要求逐条论证 ⇒ 论证即为 §4(a) 原文。
- 为什么安全（语义）：本算子 8 格**全部纯 Vector**（无 `Mmad`、无 FixPipe），`AIV_ONLY` 只是**不启 Cube 核**；
  §4(b) 明写 `blockDim/numBlocks` 在任何类型下都计 **Vector 核数** ⇒ 20/40 的核数语义不变。
- 为什么值得：`AGENTS §4(f)` 官方原文——纯 Vector 算子按 `AIC:AIV = 1:2` 混合下发时，
  **Cube 核没有指令但仍产生启动/初始化头开销**。这是 `t0` 上**唯一没测过的通道**
  （`v970-tplkt` 未发；`v983-kt` 改的是 `KERNEL_TASK_TYPE_*`，在 Tiling 模板编程下**不生效**）。
- 风险：`AGENTS §4(d)` —— 本地门禁对该宏**零校验力**（stub 里它是吞掉一切的变参宏）。唯一依据是真机先例
  `refs/others/code/op_kernel/tiling_key_linalg_pinv.h`。**若编译失败，整发 0 分**。

### H3 `op_kernel/radius.cpp` `RadiusSmallDirect`：`!segA` 发布段直落 `cS`

原形态（父包 L2656–2677）每查询 3 条满宽 op：

```
Duplicate(tmpf[t*asw], -1.0f, kk8i)                       // 预填空槽哨兵
GatherMask(tmpf[t*asw], ixf, mk8U[mOff], true, nvu, …)    // 压实进临时行
Adds(cS[rowOff], tmpf[t*asw], 0.0f, kk8i)                // 纯搬运到发布行
PipeBarrier<PIPE_V>()                                    // WAR：tmpf 下一轮被覆写
```

新形态：预填直接落 `cS[rowOff]`，`GatherMask` 的 dst 也直接是 `cS[rowOff]`，**删掉 `Adds` 纯搬运与那道 WAR 屏障**
（`segA` 支本来就是这个写法 ⇒ 两支合流，语义逐位不变：预填 `kk8` 格 `-1`，压实从第 0 格起写 `H ≤ nvu` 个点号）。

- 省下：每查询 1 条满宽 `Adds` + 每批 1 道 `PIPE_V`。
- 预计 `[MODEL]`：c1/c7 `nq=4, 1 批` ⇒ `4×36.63 + 1.04 ≈ 147 c ≈ 0.081 µs`。

### H4 `op_kernel/radius.cpp` `RadiusSmallDirect`：`segA` 的 `px` 端点按 `scB` 缓存

原形态每查询 **3 次 GM 标量读**（`a.py[scB+1]`、`a.px[scB]`、`a.px[scB+1]`），`AGENTS §0.7.5` 定价 **73 cycle/次**。
新形态：`px` 两个端点按 `scB` 缓存（`scB` 单调不减 ⇒ 稳态零 GM 读），仍保留每次 1 次 `a.py[scB+1]`。

- 改的是 `if (scB < a.bx) {…} else {…}` 两支为 `if (scB >= a.bx) { scB = a.bx - 1; }` + 缓存判据，控制流等价。
- 预计 `[MODEL]`：c2/c8 `nq=2` ⇒ 稳态省 `2×73×2 ≈ 292 c ≈ 0.16 µs`。

### H2（**默认关**，`build/v2222_make.py` 的 `USE_H2`）：`DD==2` 用 `GatherMask` 内置固定模式 1/2

官方重载见 `docs/research/vector_api.md` L170（"另有 `uint8_t src1Pattern` 的内置固定模式重载"）
与 L179–181（`D900:0071` 逐字示例：`src1Pattern = 2` 取奇数索引、紧凑压缩、`rsvdCnt` 返回个数）。
能删掉 `DD==2` 的 2×128 字 `pmsk` `Duplicate` + 两次 512 B 掩码读。
**关掉的原因**：本仓 `build/v2202_suite/shim_sort.h` 只实现 tensor 版 `GatherMask`（TU L448），
打开即 `no matching function` ⇒ **34/34 门禁无法验证**（`AGENTS §4(d)`）。要在判题机上试就把它置 `True`。

## 2. 门禁与结果

| 门 | 命令 | 结果 |
|---|---|---|
| 官方 34 用例 | `python -B build/v2202_suite/run_suite.py v2222-us4-break` | **34/34 PASS** |
| `SMALL_US=true` 版 34 用例 | `python -B build/v2222_us4_gate.py` | **34/34 PASS** |
| 静态红线 | 4 文件 366 566 B / `CRLF=0` / `loneCR=0` / ctrl=0 / `workspace[0]=0` / 无 `PRINTF/getenv` | PASS |
| 机制触达（变异体） | `python -B build/v2222_us4_gate.py --shake=h3` | **`c7-d3k8-f16 b40` 变红** ⇒ H3 真执行 |

### ⚠️ 本包最重要的发现：官方 34 用例门禁**从不进入** `RadiusSmallDirect`

`build/v2202_suite/run_suite.py` 的 TU 里写的是 `RadiusRunRange<DD, FP16>(a);` —— 只有两个模板实参，
而签名是 `<int DD, bool FP16, bool SMALL_US = false, bool USE_CSR = false>`
⇒ 34 个用例**全部**在 `SMALL_US == false` 下编译，`if constexpr (SMALL_US)` 那一支从未被实例化。

**实测证据**：把 `RadiusSmallDirect` 里的距离算式改成 `Adds(d2[t*asw], c0, -yy0[t] - 1.0f, al)`
（立刻改错 1.0，任何非全命中用例都该红），34/34 **依然全绿**。
⇒ 既往一切以"34/34 PASS"证明 µs 快路正确的说法（含 `v2209`/`v2218`）都是 **`AGENTS §4(d)` 盲点**下的空证明。
替代门禁 = `build/v2222_us4_gate.py`（只改注入段的两处调用为显式 `SMALL_US=true`，冻结文件零改动）。

## 3. 预登记判据（若发）

1. **主判据**：c1 + c7 任一格 µs 下降 **≥ 0.5 µs**（`AGENTS §0.6`：c1/c7/c8 单发可见阈值）。
2. **反证**：c1/c7 两格同时 **≥ +0.3 µs** ⇒ H1 走反（Cube 头开销不是我们付的），立即回滚 `tiling_key`。
3. **H4 验证**：c2 与 c8 **同时**下降才认（c2 是窗口计，`§0.6` 第 6 条：只有 c2 动、c1 不动 ⇒ 先怀疑窗口）。
4. **不动 ms 四格**：c3–c6 任一格 **> +1%** ⇒ 视为"加代码税"，整包作废（`AGENTS §5.5`）。

## 4. 明确不解决哪些格

- **c1/c7 的 0.888 µs 解交错删不掉**：D=3 的 AoS 步长 12 B 不是 32 B 数据块整数倍，
  内置固定模式只有周期 2/4、`WholeReduceSum` 的 `srcRepStride` 以 32 B 计、`DeInterleave` 只支持 2 路
  ⇒ 只能用 `Gather`（1.19 c/lane，见 `AGENTS §0.1` 与 `build/v2213_us4_arch/REPORT.md` §5）。
- **`B` 不能压到 4–8**：5 条独立判题负读数（`v1943` B=8 → 12.547、`v1998` B=12 → 9.583、
  `v1700` B=10 → 10.660、`v617` B=16 → 11.197、`v584` B=1 ≈ 69 µs）全部比 `t0(B)+prep+机身` 模型差
  **+2.5…+5.5 µs**，模型自己的最优也在 `B=14–15` ⇒ "低 B 省 0.8–1.2 µs"与所有可得读数**方向相反**。
- 本包**不**改 host 的 `blockDim`/tiling：c1/c7 `B=19, nq=4`、c2/c8 `B=14, nq=2` 保持不变
  （`v2220` host 与 `v2202` 逐字节相同，md5 `3A9117F4…`）。
