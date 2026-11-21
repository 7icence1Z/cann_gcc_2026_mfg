
### 17.7 三发 Compile Error 换来的：**第一件能在花额度之前发现 CE 的仪器**

三发 CE 的真因全部是**我自己的落盘/拼接自伤**，不是 AscendC API：
1. v445/v446：替换区间取到 `}  // namespace radprobe` 末尾 ⇒ **连 `using namespace AscendC;` 与 `matmul` 桩一起删掉**；
2. v447：注释里的 `` `n `` 被 **PowerShell 展开式 here-string** 解释成换行 ⇒ 磁盘上落下 `amespace matmul { … }` 这种非注释残句。

⇒ 两条纪律（已进 `ops/radius/v448-aicexport4/NOTES.md` §1）：
- **C++ 文本一律用 `write`/`edit` 工具落盘，禁止用 PowerShell 展开式 here-string 承载代码**（反引号是它的转义符）；
- **探针包发炮前必须先过本地语法门**。

仪器（新建，2 秒、零额度）：`build/research/aicshim/{shim_aic.h, check_probe.py}` ——
把包里的**探针块**抽出来，与一套 **cube 侧语法桩**（`LocalTensor`/`GlobalTensor`/`Mmad`/`Fixpipe`/`FixpipeParamsV220`/
`SetFlag<HardEvent::…>`/`PipeBarrier<PIPE…>`，只有声明没有语义）一起 `g++ -fsyntax-only -Wall -Wextra`。

**标定（三个已知答案）**：`v441`（平台编过）⇒ **OK**；`v447`（平台 CE）⇒ **FAIL**；`v448` ⇒ **OK**。
它盖不住「真 API 签名与我桩不符」，但盖得住这三发犯的**全部**错误类型。

### 17.8 额度与增量

本半天 9 发：`v441×2`（CE, RE）、`v442`（**8/8 Pass**）、`v443`（RE）、`v444`（RE）、`v445/v446/v447`（CE）、`v448`（在飞）。
⇒ **已花 9 发，其中 4 发是 CE 自伤**（这笔学费全部买了 §17.7 那件仪器）。
剩 ≈23。最佳仍是 `v431-pairnb` 22.09。
