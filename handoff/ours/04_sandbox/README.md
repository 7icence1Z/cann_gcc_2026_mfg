# 04 · 语义沙箱：不需要 NPU，也能验证你的改动"没改语义"

> 用法从仓库根目录看：
> ```bash
> cd handoff/ours/04_sandbox
> python3 -B suite.py                       # 拍这里的 work/radius.cpp（= 基线副本）
> python3 -B suite.py --kernel ../../gpt/scratch/mine.cpp    # 拍你改的副本
> ```
> 全文路径都相对于 `handoff/ours/`。

## 它是什么

一份能跑在**普通 Linux（或 Windows）+ g++ + numpy** 上的**逐字节等价性对拍器**。
它把 `03_code/kernel/radius.cpp` 里 `[CORE-BEGIN]..[CORE-END]` 之间的**纯语义段**抽出来，
用一份自写的 AscendC shim（`harness/shim2dt.h`：`GatherMask` / `Gather` / `CompareScalar` /
`WholeReduceMax` / `Cast` / `Mul` / `DataCopyPad` … 都是**真语义实现**，不是空桩）在 CPU 上跑。

同一份内核编**两列**：

| 列 | 编译方式 | 实际执行的路 |
|---|---|---|
| **A** | 不定义 `RADIUS_HAVE_VEC` | 逐查询标量链（`RadiusScanQuery`，语义最简单、真机 8/8 验过） |
| **B** | 定义 `RADIUS_HAVE_VEC` | 向量臂（`RadiusGridScan` / `RadiusVecGateScan*`，主力路径） |

然后逐字节比较两列输出。

## 怎么用

```bash
cd 04_sandbox
python3 -B suite.py                  # 全量 29 个用例（本机实测 8.4 秒）
python3 -B suite.py --quick          # 9 个代表用例（改一行代码时的快检，约 3 秒）
python3 -B suite.py --list           # 只列用例
python3 -B suite.py -v               # 每格多打一个输出字节数
python3 -B suite.py --kernel work/xxx.cpp     # 拍另一个内核副本
GXX=/usr/bin/g++ python3 -B suite.py          # 或 --gxx /usr/bin/g++
```

**改代码的方式**：把你要改的内核复制成 `work/mine.cpp`，改它，然后
`python3 -B suite.py --kernel work/mine.cpp`。**不要改 `03_code/kernel/radius.cpp`**（那是基线原件）。

退出码 `0` = 29/29 一致。

## 期望输出

```
== suite.py ==
  kernel : .../work/radius.cpp  (98056 B)
  g++    : /usr/bin/g++
  cases  : 29
  编译 OK: A / B 两列
  n256-d2-k8             A==B: True
  ...
RESULT: PASS   (0 组不一致 / 共 29)
```

不一致时会打 `首个差异 @ byte N`，并给出 A/B 两个输出文件路径（`work/_out/<case>.A.txt` / `.B.txt`）——
可以直接用 `cmp -l` 或写脚本定位到槽号。

## 用例覆盖（29 组，种子 = `crc32(名字)`，可复现）

- `n` 覆盖 256 / 257 / 1025 / 2048 / 2049 / 4097 / 16385（**跨过 `n>=256` 与 `NB=2048` 两条门限**）
- `D = 2 / 3`；`fp32 / fp16`；`k = 4 / 8 / 16 / 32 / 64 / 128`
- `r = 0`（全空）/ 稀疏 / 稠密 / `r=100`（顶满 K，压空槽与尾段）
- `ignore_same_index` 开 / 关；`m` 从 33 到 4097（含 `m=75` 与 `m=4097` 两个极端）
- 专为写端攒批准备的两格：`packmix` / `packofl`（半对齐、跨核边界）

## ⚠️ 它证明什么 / 不证明什么（**这段最重要**）

**证明**：向量臂与标量链在 29 组输入上**输出逐字节相同** ⇒ 改动没有改语义。

**不证明**（三条都用真机 WA/RE 付过学费）：
1. **AscendC API 签名对不对** —— shim 是我们自己写的，名字对不代表真机有那个重载；
2. **DMA 的对齐 / 同步 / 事件约束** —— `Work` 里没有任何时序模型。第 171/172 炮
   （`v383`/`v384`）都是 **29/29 PASS + 真目标编译 rc=0**，台上照样 WA；
3. **性能** —— 这里完全不测时间，CPU 上的快慢与 910B3 无关。

⇒ 纪律：**语义对了只是拿到了"可以上机"的资格票，不是"会赢"的证明。**
凡是把异步 DMA 塞进标量循环、或者新引入硬件事件的改动，**上机前必须有一次真机 OUTBIN 逐字节对拍**
（见 `01_context/12_measured_laws.md` §10）。

## 目录

```
04_sandbox/
  suite.py                 对拍器（入口）
  harness/
    ab2dt.py               用例生成 + 编译 + 运行 + 取输出（被 suite.py 调用）
    radius_hostsim.py      内核抽取（[CORE-BEGIN]..[CORE-END]）+ 平台前置宏
    radius_ref.py          Python 参考实现（golden，逐槽语义，题面口径）
    shim2dt.h              AscendC 语义 shim（向量原语的真实现）
    drv.cpp                驱动：把一组输入喂进内核、把输出写文件
  work/
    radius.cpp             可编辑的内核副本（= 基线 98 056 B）
    _out/                  生成的 .cpp / 可执行文件 / 输出（可删）
    _suite_full.log        最近一次全量跑的结果
```

## 依赖

`python3`（≥3.8）+ `numpy`；`g++`（支持 `-std=c++17`，MinGW-W64 15.2 与 GCC 13 都验过）。
**不需要 CANN、不需要 NPU。**
