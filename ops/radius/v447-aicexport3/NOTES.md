# v447-aicexport3 —— v445/v446 两发 Compile Error 的真因：拼接时删掉了 `using namespace AscendC;` 与 `matmul` 桩

> 血统：`ops/radius/v446-aicexport2`（**Compile Error**）、`v445-aicexport`（**Compile Error**）。
> 本包 sid：**未发**（发完回填）。

## 1. 两发 CE 的真因（不是 API 不对，是我拼接时删多了）

我把探针块内联进 `radius.cpp` 时，替换区间从 `// ===== [v441] probe body inlined` 一直到
`}  // namespace radprobe` 的末尾。这个区间**把紧挨在 `namespace radprobe` 之前的四行也一起吃掉了**：

```cpp
using namespace AscendC;              // ← 探针在文件的 using-declaration 之前，没它整段 AscendC 符号全 undeclared

namespace matmul {                    // ← MIX 生成代码在函数外注入 matmul::clearWorkspace(workspace)，
template <typename T>                 //    没这个桩就是 `use of undeclared identifier 'matmul'`
__aicore__ inline void clearWorkspace(T) {}
}
```

这两条在 devlab 上**各踩过一次**（build #1：`no template named 'LocalTensor'`；build #2：`use of undeclared identifier 'matmul'`），
内联时又踩了一次 ⇒ 两发判题额度换来一条纪律：

> **内联探针后必须逐条核这几样，一条不齐不许发**：
> ① `namespace radprobe {` 与 `}  // namespace radprobe` 各 1 处；
> ② 探针块**之前**有 `using namespace AscendC;`；
> ③ 有 `namespace matmul { … clearWorkspace(T) {} }` 桩。

## 2. 唯一变量（相对 v446）

**只加回上面那四行**。`AivFill`（标量 `SetValue` 铺 1.0f）、`AivGate`（int32 读 `0x10101010`）、
`AicBody`（`DataCopy(nd2nz)` → `LoadData` → `LoadDataWithTranspose` → `Mmad` 64×64×16 → `Fixpipe<int8,float,QF322B8_PRE>`）
与 v446 **逐字相同**。

## 3. 判读

| 台面 | 结论 |
|---|---|
| **8/8 Pass** | AIC 的 DMA + Mmad + int8 Fixpipe **真的执行** ⇒ cube 三态方案开工（c4 → ~460 µs，预期均分 +1~+2.5） |
| **Wrong Answer** | 要么链没跑完，要么 AIV 的 `1.0f` 铺垫输给了 AIC 的读取（跨核无同步）⇒ `v448` 把判据换成「导出窗相对预铺值变化」以剔除第二种 |
| **Runtime Error** | 标量访问不是病灶（v444 已排除那种解释）⇒ 故障在 `DataCopy(nd2nz)`/`LoadDataWithTranspose`/`Mmad`/`Fixpipe` 之一，且这座机器上 MIX 的 cube 侧整体不可用 ⇒ cube 线止损 |

## 4. 台面结果

**未发。**

## 5. 台面结果

sid `6b0138ac85ad43bbe048f6d2`：**Compile Error**。根因 = 注释里的 `` `n `` 被 PowerShell 展开式 here-string 解释成换行，落盘成 `amespace matmul { … }` 残句（见 v448 NOTES §1）。
