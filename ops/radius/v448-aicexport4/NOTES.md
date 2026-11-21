# v448-aicexport4 —— 修掉注释里的换行地雷 + 第一次过本地探针语法门

> 血统：`ops/radius/v447-aicexport3`（**Compile Error**）、`v446/v445`（**Compile Error**）。
> 本包 sid：**未发**（发完回填）。

## 1. v447 的 Compile Error：**注释里的一个 `` `n `` 被 PowerShell 解释成换行**

我用 PowerShell 的展开式 here-string 把一段带行内代码的注释写进内核，其中

```cpp
//   ② `namespace matmul { clearWorkspace }` 桩 ……
```

里的 `` `n `` 是 **PowerShell 的换行转义**，于是磁盘上的落盘结果变成两行：

```cpp
//   ② 
amespace matmul { clearWorkspace } 桩 ……
```

`amespace matmul { … }` 不在注释里、也不是合法语句 ⇒ CE。**三发 CE 里有两次是这类自伤**（v445/v446 是区间取多了，
v447 是转义符）。⇒ **纪律：C++ 文本一律用 `write`/`edit` 工具落盘，禁止用 PowerShell 展开式 here-string 承载代码。**

## 2. 本次新增的本地仪器（这才是真正的产出）

`build/research/aicshim/`：
- `shim_aic.h`：AscendC **cube 侧语法桩**（`LocalTensor`/`GlobalTensor`/`Nd2NzParams`/`LoadData2DParams`/
  `LoadData2dTransposeParams`/`MmadParams`/`FixpipeParamsV220`/`Mmad`/`Fixpipe`/`SetFlag<HardEvent::…>`/`PipeBarrier<PIPE…>`），
  **只有声明没有语义** —— 目的只是让 clang/g++ 能报「名字/类型/括号/注释」这类错。
- `check_probe.py`：从包里抽出**探针块**（`namespace radprobe {` 之前最近的 `// ===== [vNNN]` 起，到 `}  // namespace radprobe`），
  与桩一起 `g++ -std=c++17 -fsyntax-only -Wall -Wextra` 编一遍。

**仪器标定（三个已知答案的包）**：

| 包 | 平台台面 | 本地语法门 |
|---|---|---|
| `v441-mixprobe` | 编过、Runtime Error | **SYNTAX OK** ✅ |
| `v447-aicexport3` | Compile Error | **SYNTAX FAIL**（指出第 6 行炸掉） ✅ |
| `v448-aicexport4`（本包） | — | **SYNTAX OK** ✅ |

⇒ 这是本项目第一件**能在花额度之前发现 CE 的仪器**。今后任何探针包**先过这一关再发**（成本 2 秒、零额度）。
它盖不住真 API 签名不符（桩是我按已知用法写的），但盖得住我这几发犯的全部错误类型。

## 3. 唯一变量（相对 v447）

**只修那一行注释**。探针逻辑与 v447 逐字相同：
AIV 用标量 `SetValue` 把 `wsA`/`wsB` 各 2048 个 float 铺成 `1.0f`（`Process()` 之前）；
AIC 只做 `DataCopy(nd2nz)` → `LoadData` → `LoadDataWithTranspose` → `Mmad` 64×64×16 → `Fixpipe<int8,float,QF322B8_PRE>`（`deqScalar=1.0f`），
**0 处 `__gm__` 标量读/写**；AIV 在 `Process()` 之后用 int32 读 `wsI8` 前 4096 B，命中 `0x10101010` ≥1000 个 word ⇒ Pass，否则写 `out[0] = -2`。

## 4. 判读

| 台面 | 结论 |
|---|---|
| **8/8 Pass** | AIC 的 DMA + Mmad + int8 Fixpipe **在这台机器上真的执行** ⇒ int8 三态 cube 立项（c4 → ~460 µs） |
| **Wrong Answer** | 链没跑完，或 AIV 的 `1.0f` 铺垫输给了 AIC 的读取（跨核无同步）。`v449` 把判据换成「导出窗相对预铺值变化」以剔除后者 |
| **Runtime Error** | 标量访问不是病灶 ⇒ 故障在 `DataCopy(nd2nz)`/`LoadData`/`LoadDataWithTranspose`/`Mmad`/`Fixpipe` 内，MIX 的 cube 侧在这台机器上不可用 ⇒ cube 线止损 |

## 5. 台面结果

sid `6b013b1385ad43bbe04e2e14`：**Runtime Error**。语法门通过（本地 `check_probe.py` SYNTAX OK），AIC 侧**零 `__gm__` 标量访问**、只留 `DataCopy(nd2nz)` → `LoadData` → `LoadDataWithTranspose` → `Mmad` → `Fixpipe<int8>`；AIV 侧在 `Process()` 前用标量 `SetValue` 铺 4096 个 1.0f、之后用 int32 读 1024 个 word。
⇒ **两个未分离的变量**：(a) AIC 的 cube 链本身；(b) AIV 那 4096 次 workspace 标量写。
⇒ 下一发（`v449`）把 (b) 拿掉，只剩 (a)：Pass/WA 都表示 cube 链**不崩**，那时病灶就是 AIV 的 GM 标量铺垫，换 `Duplicate` 即可；RE 则 cube 线止损。

### 5.1 后续：AIV 变量已被 `v449` 排除

`v449-aicnodef` 去掉 AIV 侧全部探针（4096 次 `SetValue` 与 gate 判定），**仍然 Runtime Error**
⇒ v448 的 (b) 变量不是病灶，崩在 **AIC 臂自己**。见 `v449-aicnodef/NOTES.md` §5。
