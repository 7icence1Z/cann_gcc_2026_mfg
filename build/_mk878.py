#!/usr/bin/env python
# -*- coding: utf-8 -*-
r"""[v878/v880] 生成 4 个包：3 个入口地板探针 + 1 个真候选（blockDim 40）。

包（血统全部 = `v870-slim-mech`）：
  A. `v878-entryfloor`         Process 第一行 return，host 逐字节不动
                               ⇒ 计时 = host tiling + tiling 搬运 + launch + 同步
  B. `v878-entryfloor-slimhost` 内核与 A **逐字节相同**，host 的 TilingFunc 砍到最小
                               ⇒ A − B = host tiling CPU 成本（唯一变量在 host）
  C. `v878-entryfloor-bigblock` 内核与 A 逐字节相同，host 把 blockDim 钉死 40
                               ⇒ C − A = 块数（20 → 40）对固定开销的贡献
  D. `v880-block40`             **真内核**（不是探针）：唯一变量 = host 里钳 20 的上限改 40

三条纪律在本脚本里的落地：
  * 只新建 `ops/radius/<新包>` 与 `build/_mk878.py`、`build/floorc3/**`；
    既有文件一个字节都不写（本脚本对 v870 只读）。
  * 所有文本**显式 newline='\n'** 写出，写完立刻数 `\r\n`，必须为 0（AGENTS §7 坑 1b）。
  * 探针包**必须能被真工具链编译**：这里用两把尺子
      ① kernel 全文（含 `radius()` 入口与 `KernelRadius`）用 mingw g++ + 自写 shim 全文编译
         —— `build/_suite_vec.py` 只抽 `[CORE-BEGIN]..[CORE-END]`，**从不编译 Process**，
            所以它对探针包毫无意义（探针里那段本来就是空的）；
      ② host 用 `build/hostwin/stub` 那套形状桩 `-fsyntax-only`（桩 ≠ 真头文件，只抓硬错）。

用法：python -X utf8 -B build\_mk878.py
"""
import hashlib
import io
import os
import shutil
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
OPSR = os.path.join(ROOT, 'ops', 'radius')
BASE = os.path.join(OPSR, 'v870-slim-mech')
GXX = r'C:\mingw64\bin\g++.exe'
STUB = os.path.join(ROOT, 'build', 'hostwin', 'stub')
SHIM2DT = os.path.join(ROOT, 'build', 'research', '2dtile', 'shim2dt.h')
FLOOR = os.path.join(ROOT, 'build', 'floorc3')

F_TIL = os.path.join('op_kernel', 'radius_tiling.h')
F_KEY = os.path.join('op_kernel', 'tiling_key_radius.h')
F_KRN = os.path.join('op_kernel', 'radius.cpp')
F_HST = os.path.join('op_host', 'radius.cpp')


def rd(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def wr(p, text):
    d = os.path.dirname(p)
    if d and not os.path.isdir(d):
        os.makedirs(d)
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)


def md5s(t):
    return hashlib.md5(t.encode('utf-8')).hexdigest().upper()


BASE_KRN = rd(os.path.join(BASE, F_KRN))
BASE_HST = rd(os.path.join(BASE, F_HST))
BASE_TIL = rd(os.path.join(BASE, F_TIL))
BASE_KEY = rd(os.path.join(BASE, F_KEY))
L = BASE_KRN.split('\n')


def seg(a, b):
    """1-based inclusive line range -> text (trailing \n)."""
    return '\n'.join(L[a - 1:b]) + '\n'


# --------------------------------------------------------------------------
# 探针内核：留 ① `RadiusCoreArgs`（SetTiling 要写它）② `KernelRadius` 的
#            Init/SetTiling（**逐字**，保证"host 参数读完 + 解包"这段照常发生）
#            ③ `radius()` 入口（**逐字**：GET_TILING_DATA_WITH_STRUCT ⇒ tiling DMA 照常）
#           砍掉：整个 CORE 主体（1900 行向量实现）
# --------------------------------------------------------------------------
STRUCT = seg(61, 93)          # `struct RadiusCoreArgs {...};`（含上方一行注释）
CLASS = seg(1919, 1985)       # `template <class DT_X> class KernelRadius { ... };`
WRAPPER = seg(2138, 2154)     # `template <typename DT_X> __global__ ... radius(...)`

PROBE_HEAD = '''// [v878] 入口地板探针 —— 血统 `v870-slim-mech`（内核 md5 04D9720CD00CDCC59E1D0FC2E75D74BB）
//
// ⚠️ 这是探针，输出必定不正确，判题会 WA，**这是预期**（本包不参与选优，只量地板）。
//
// 本包唯一变量：`KernelRadius<DT_X>::Process` **第一行**直接 `return;`
//   ⇒ 不建表、不搬点、不算距离、一个输出字节都不写；
//   但 `radius()` 入口、`GET_TILING_DATA_WITH_STRUCT`（tiling DMA）、`Init`、`SetTiling`
//   全部**逐字保留** ⇒ 计时 = host tiling + tiling 搬运 + launch + 同步 = "判题机为空跑本算子要付的钱"。
//   host 侧 `op_host/radius.cpp` 与 v870 **逐字节相同**（blockDim 仍按 wide_axis 分档 20/40）。
//
// 保留骨架、砍掉 CORE 主体（净 −12x KB）：代码体积本身有税（AGENTS §0.5 第 2 条：0.005 µs/KB
//   ⇒ 130 KB ≈ 0.6 µs），所以本包的读数与历史 `v623-entryfloor` 的 **5.090 µs** 不可直接相减，
//   只与同夜的 A/B/C 三发互相比。
#include "kernel_operator.h"
using namespace AscendC;
#include "radius_tiling.h"
#include "tiling_key_radius.h"

namespace {

'''

PROBE_TAIL = '''}  // namespace

'''


def probe_kernel(process_body):
    return (PROBE_HEAD + STRUCT + '\n' + CLASS + '\n'
            + 'template <class DT_X>\n'
            + '__aicore__ inline void KernelRadius<DT_X>::Process() {\n'
            + process_body
            + '}\n\n' + PROBE_TAIL + WRAPPER)


PROC_RET = ('''    // [唯一变量] 第一行直接返回：这是探针，输出必定不正确，判题会 WA，**这是预期**。
    return;
''')

PROC_SYNC = ('''    // [唯一变量] 只做「读 tiling + 取块号 + 切查询区间」这件真内核在第一次屏障之前做的事，
    //   然后**过一道 `SyncAll()` 硬同步**再返回。
    //   ⇒ 与 `v878-entryfloor` 的差值 = 「一次核间屏障」的钱（AGENTS §4.4：硬同步要配
    //      `KERNEL_TYPE_MIX_AIV_1_0`，本包入口那行**逐字沿用 v870**）。
    //   安全性：`m/k/bn/bid` 逐核同值且**没有任何条件 return 在它前面** ⇒ 不存在"有人不进屏障"的死锁；
    //      v870 内核本身**没有** `SyncAll`（全文件只有注释提到），所以这道屏障是**本包唯一新增的运行时动作**。
    //   这是探针，输出必定不正确，判题会 WA，**这是预期**。
    const int64_t m = static_cast<int64_t>(td_.m);
    const int64_t bn = static_cast<int64_t>(GetBlockNum());
    const int64_t bid = static_cast<int64_t>(GetBlockIdx());
    const int64_t q0 = (m > 0 && bn > 0) ? (m * bid / bn) : 0;
    const int64_t q1 = (m > 0 && bn > 0) ? (m * (bid + 1) / bn) : 0;
    args_.q0 = q0;
    args_.q1 = q1;
    SyncAll();
    return;
''')


# --------------------------------------------------------------------------
# host 变体
# --------------------------------------------------------------------------
def host_cap40():
    old = '        int32_t cap = wide_axis ? block_dim : 20;'
    new = ('        // ===== [v880-block40 · 本包唯一变量] 宽度上限 20 -> 40 =====\n'
           '        //   判题机 = **40 个 AIV 核**（AGENTS §0.0），而我们每一格都只开 20 个（wide_axis 真时取满）\n'
           '        //   ⇒ 窄轴四格（c1/c2/c7/c8）**只用了半台机器**。原值 20 的理由（v870 host L116-147 逐字）：\n'
           '        //     v596/v598（不压核）vs v597/v599（全压 20）：µs 四格 B=20 快 1~2.2×，ms 四格 B=核数 快 2.0×\n'
           '        //     ⇒ v616 的 wide_axis 就是那两支的合并。历史 blockDim 扫描只测过 **16/20/24/48**，\n'
           '        //     48 那一发 21.50 µs 很可能是「48 > 40 ⇒ 两波」的波前效应 ⇒ **40 是唯一没测过的值**。\n'
           '        //   反证条件（预登记）：c1/c7 上出现 ≥1.3× 提速 ⇒ 半台机器是最大的单点荒废；\n'
           '        //     几乎无变化 ⇒ 「MIX 口径已用满 / B=20 就是µs格最优」，本条永久关闭。\n'
           '        //   `num_cores_aiv == 40` 时本行等价于**删掉上限**：blockDim = min(AIV核数, m)。\n'
           '        int32_t cap = wide_axis ? block_dim : 40;')
    assert BASE_HST.count(old) == 1, 'cap 行没找到/不唯一'
    return BASE_HST.replace(old, new)


def host_pin40():
    a = '        // 查询是唯一的并行轴'
    b = '        context->SetBlockDim(block_dim);\n'
    i = BASE_HST.index(a)
    j = BASE_HST.index(b)
    new = ('        // ===== [v878-entryfloor-bigblock · 本包唯一变量] blockDim 钉死 40 =====\n'
           '        //   把 v870 的「min(AIV核数, m) 再被 wide_axis 钳到 20」（原 L111-152 整段）删掉，\n'
           '        //   直接写 40（判题机 = 40 个 AIV 核）⇒ 与 `v878-entryfloor`（同内核、窄轴格 20 块）\n'
           '        //   的差值 = **块数 20 → 40** 对固定开销的贡献；其余一字未动。\n'
           '        //   安全性：查询切分是 `q0 = m*bid/bn / q1 = m*(bid+1)/bn`，`q0 >= q1` 有显式早退\n'
           '        //   （v870 kernel L2031-2035）；内核无 `SyncAll`、workspace = 0 ⇒ 没有跨核耦合。\n'
           '        context->SetBlockDim(40);\n')
    return BASE_HST[:i] + new + BASE_HST[j + len(b):]


SLIM_TILING = r'''// Host侧Tiling实现 —— [v878-entryfloor-slimhost] 探针：tiling 段砍到最小
//
// ⚠️ 这是探针，输出必定不正确，判题会 WA，**这是预期**。
//
// 内核与 `v878-entryfloor` **逐字节相同**（md5 见本包 NOTES），唯一变量就在本文件：
//   只留四件事 —— ① 选对 tiling key ② 填 tiling 结构体 ③ 开核 ④ workspace = 0
//   ⇒ (v878-entryfloor) − (本包) = **host tiling 的 CPU 成本**。
// 砍掉的（全部只算不用的活）：platform/GetCoreNumAiv、4× `GetInputShape` + 空指针判、
//   `GetStorageShape().GetDim()` 若干次、`GetInputDesc(0)->GetDataType()` 那次**保留**（tiling key 要用）、
//   三个 attr 的读与默认值、`r2` 的乘除、那个「计时尺子」的 mw/spin 计算（它算完**从不写回** tiling，
//   本来就是死代码，见 v870 host L78-108）、qblk 分档、wide_axis 分类与两次 clamp。
// 保留 `GetInputDesc(0)` 是**故意**的：tiling key 决定框架发哪个 kernel 变体，省了就不是"更省的同一件事"。
// blockDim 固定 20：与 `v878-entryfloor` 在用例 1 上的实际值一致（该格 m=75 ⇒ min(40,75)=40 ⇒ 钳到 20），
//   ⇒ 两个包的差异只剩 host CPU 那一项，块数不可混淆。
#include "register/op_def_registry.h"
#include "tiling/platform/platform_ascendc.h"

#include "../op_kernel/radius_tiling.h"
#include "../op_kernel/tiling_key_radius.h"

namespace optiling {
    static ge::graphStatus TilingFunc(gert::TilingContext *context) {
        ge::DataType dtype_x = context->GetInputDesc(0)->GetDataType();
        uint32_t DT_X = static_cast<uint32_t>(dtype_x);
        ASCENDC_TPL_SEL_PARAM(context, DT_X);

        RadiusTilingData *tiling = context->GetTilingData<RadiusTilingData>();
        tiling->n = 0u;
        tiling->m = 0u;
        tiling->d = 0u;
        tiling->k = 0u;
        tiling->bx = 0u;
        tiling->by = 0u;
        tiling->isFp16 = (dtype_x == ge::DT_FLOAT16) ? 1u : 0u;
        tiling->ignoreSame = 0u;
        tiling->r = 0.0f;
        tiling->r2 = 0.0f;
        tiling->spin = 0u;
        tiling->qblk = 0u;

        context->SetBlockDim(20);

        size_t *currentWorkspace = context->GetWorkspaceSizes(1);
        currentWorkspace[0] = 0;
        return ge::GRAPH_SUCCESS;
    }
}  // namespace optiling

'''


def host_slim():
    tail = BASE_HST[BASE_HST.index('namespace ge {'):]
    return SLIM_TILING + tail


# --------------------------------------------------------------------------
# NOTES.md
# --------------------------------------------------------------------------
COMMON_GATE = '''## 门禁（本包为什么不能跑 `_suite_vec` / `_suite_cells`）

`build/_suite_vec.py` 与 `_suite_cells.py` 编译的是内核文件里 `[CORE-BEGIN]..[CORE-END]` 那一段
（用 `ab2dt.py` 的 `extract_core`），本包**没有那段**（向量实现整段删掉）⇒ 两个脚本对本包
**N/A，不是 PASS 也不是 FAIL**。且探针不写输出 ⇒ 就算强行跑，"两列逐字节相同"也只是"两边都没写"，零信息。

本包的编译面由 `build/_mk878.py` 用两把独立的尺子验：

1. **kernel 全文编译**（`C:/mingw64/bin/g++.exe -std=c++17 -fsyntax-only`，自写 shim 提供
   `__gm__/__aicore__/__global__/GM_ADDR/LocalTensor/GetBlockNum/GetBlockIdx/SyncAll/
   KERNEL_TASK_TYPE_DEFAULT/REGISTER_TILING_DEFAULT/GET_TILING_DATA_WITH_STRUCT`），
   并且**显式实例化** `radius<float>` 与 `radius<half>`（模板体真的被类型检查，不是只过词法）。
   ⚠️ 这是本仓**第一次**把 `Process()` 与 `radius()` 入口一起编译（`_suite_vec` 从不碰它们）。
2. **host 语法**：`build/hostwin/stub` 那套形状桩 + `-fsyntax-only`（桩 ≠ 真头文件 ⇒ 只抓硬错）。

两者都不证真机编译通过、不证性能（AGENTS 仪器表）。
'''


def notes_env(name, extra_var):
    return ('''# %s —— 入口地板探针（⚠️ 输出必定不正确）

## 血统

* 父包：`v870-slim-mech`（当前血统基线）
* 父包内核 `op_kernel/radius.cpp` md5 = `04D9720CD00CDCC59E1D0FC2E75D74BB`（131316 B）
* 父包 host `op_host/radius.cpp` md5 = `%s`（%d B）
* 本包 4 文件 + 本 NOTES：`op_kernel/radius.cpp`（探针）、`op_kernel/radius_tiling.h`（逐字）、
  `op_kernel/tiling_key_radius.h`（逐字）、`op_host/radius.cpp`（%s）

## ⚠️ 探针声明（先看这一条）

**这是探针，输出必定不正确，判题会 WA，这是预期。**
它不是候选包、不参与选优，唯一目的是把 `c2 = 7.430 µs` / `c8 = 7.683 µs` 里那层
**与数据无关的固定开销**量出来（历史 `v623-entryfloor` 读 5.090 µs，旧口径）。

%s
''' % (name, md5s(BASE_HST), len(BASE_HST.encode('utf-8')),
       '逐字节 = 父包' if 'slimhost' not in name and 'bigblock' not in name else '见下「唯一变量」',
       extra_var))


NOTES_A = ('''## 本包唯一变量

`op_kernel/radius.cpp`：`KernelRadius<DT_X>::Process` **第一行** `return;`。
host **一个字节都不动**（含 blockDim 的 wide_axis 分档：窄轴格仍是 20）。

保留的骨架（逐字）：`radius()` 入口 + `KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIV_1_0)` +
`REGISTER_TILING_DEFAULT` + `GET_TILING_DATA_WITH_STRUCT`（⇒ tiling DMA 照常）+ `Init` + `SetTiling`。
⇒ 计时 = **host tiling + tiling 搬运 + launch + 同步**。

## 预期读数（**全部 `[UNVERIFIED]`**：本机没有 NPU / CANN，一条都没测）

| 量 | 预期 | 依据 |
|---|---|---|
| 用例 1（唯一能回传耗时的格） | **4.5 ~ 6.0 µs** | 历史 `v623-entryfloor` 5.090（旧内核 141 KB，回来得比本包晚、代码体积税 ≈0.6 µs） |
| 与 `v870-slim-mech` 的 c2 7.430 比 | 低 **1.4~2.9 µs** | 那 1.4~2.9 µs 就是"该扫的点"之外的一切 |

⚠️ 判题**只在首个 WA 之前回传耗时**（本仓多次读数如此：`v623` 只有用例 1 有数，2–8 全 `S`）
⇒ 本包实际只买到一个读数，**用例 1**。而用例 1 的 blockDim = 20，与 c2/c8 同档（它们的 m = 20
⇒ `min(40,20) = 20`）⇒ **用例 1 的固定开销对 c2/c8 是可比的口径**，对 c3–c6（wide_axis，40 块）不是。

## 判读判据（预登记）

1. 与 `v878-entryfloor-slimhost`（同内核、host 砍到最小）相减 ⇒ **host tiling CPU 成本**。
   若 ≥ 1.5 µs ⇒ 用户假设成立（host 侧是杠杆）；若 ≈ 0 ⇒ host 侧无油水，钱在 launch 形态上。
2. 与 `v878-entryfloor-bigblock`（同内核、blockDim 钉 40）相减 ⇒ **块数**的固定开销。
3. 反证：三发都 ≈5 µs 而 `tbest` 仍 4.5 ⇒ 结论是"对手的调用形态更轻"，那就去
   `build/floorc3/REPORT.md` §1.4 那张 host 成本清单里逐行找，不要再发同形探针。

''' + COMMON_GATE + '''
## sid

未发（本机无判题额度操作权；由 lead 决定发炮）。
''')

NOTES_B = ('''## 本包唯一变量（在 host，不在内核）

`op_host/radius.cpp`：`TilingFunc` 砍到最小（只留 tiling key / 填结构体 / `SetBlockDim(20)` / `workspace=0`）。
**内核与 `v878-entryfloor` 逐字节相同**（同 md5）⇒ 两包的差 = **host CPU 时间**这一项，块数已对齐（都是 20）。

三层结构全部保留（`namespace optiling` 的 TilingFunc、`namespace ge` 的 InferShape/InferDataType、
`namespace ops` 的 `Radius : public OpDef` 注册），只改 tiling 函数体。

## 预期读数（`[UNVERIFIED]`）

| 量 | 预期 | 依据 |
|---|---|---|
| 与 `v878-entryfloor` 的差 | **≈ 0（< 0.3 µs）** | 见下：父包 host 里**根本没有循环**，也没有 per-element 读 |

**代码事实（不是猜）**：`v870` host 全文 204 行，
`GetInputShape` **4 次**（L24-27）、`GetStorageShape().GetDim()` **5 次**（L33-37）、
`GetInputDesc(0)` 1 次（L42）、`GetAttrs` 1 次 + 3 次取值（L47-50）、`GetTilingData` 1 次（L56）、
tiling 结构体写 **12 次**（L57-68 + L109，全是常量大小）、`GetCoreNumAiv` 1 次（L19）、
`SetBlockDim` 1 次、`GetWorkspaceSizes(1)` 1 次。
**循环 0 个、per-element 读 0 个、动态分配 0 个** ⇒ 全都是几百 ns 量级的指针解引用。
⇒ 本发大概率**读不出差**。**这个"读不出差"本身就是最有价值的结论**：它把 5.090 里
"host tiling CPU 时间"这一项划掉，剩下的只能落在 launch 形态（blockDim / 多次 launch / 同步）。

## 判读判据（预登记）

* 若真的读出 ≥1.5 µs 的差 ⇒ 与上面的代码事实矛盾 ⇒ 先怀疑读数（窗口/噪声），再怀疑桩，
  最后才怀疑"框架侧对 tiling 函数有隐藏成本"（如 context 首次触碰的 cache miss）。
* 若 ≈0 ⇒ **host 侧关线**，精力全投 `v878-entryfloor-bigblock` 的块数差与 `v880-block40`。

''' + COMMON_GATE + '''
## sid

未发。
''')

NOTES_C = ('''## 本包唯一变量（在 host）

`op_host/radius.cpp`：把 v870 的「`blockDim = min(AIV核数, m)` 再被 `wide_axis` 钳到 20」
（原 L111-152 整段）删掉，改成一个字面量 `context->SetBlockDim(40);`。
内核与 `v878-entryfloor` 逐字节相同。

⚠️ 与 `v880-block40` 的区别：`v880` 是**真内核 + cap 改 40**（候选）；本包是**探针内核 + 钉死 40**
（只量地板）。两个包是同一旋钮的"地板"和"地板＋实活"两端。

## 预期读数（`[UNVERIFIED]`）

| 量 | 预期 | 依据（判题机读数，v578/v579 两个**空核**探针） |
|---|---|---|
| c1（用例 1）| **8.3 ~ 9.0 µs** | 派发税 `t(B) = 3.55 + 0.121·B`（B=1 ⇒ 3.547、B=48 ⇒ 9.250）⇒ B=40 ⇒ 3.55+4.84 = **8.39** |
| 与 `v878-entryfloor`（B=20）的差 | **+2.2 ~ +2.5 µs** | `0.121 × 20 = 2.42` |

⚠️ 这里有一个**必须先说清的陷阱**：只有**窄轴**格被钳 20（`wide_axis = n >= 8192 || m*k >= 65536`）。
c3–c6 的 `wide_axis` 全为真 ⇒ 它们**本来就用满 40 块**，本包与 `v880-block40` 对它们**一个字节都不变**；
c2/c8 的 `m = 20` ⇒ `min(40,20) = 20`，钳 20 是**空操作**。⇒ 这一刀实际只动 **c1 与 c7**（m = 75，两个 TP1 格）。

## 判读判据（预登记）

* 若 c1 读数 ≈ 8.4（比 5.09 高 2.4 以上）⇒ **块数税是真的**，同时证明"再给 µs 格加核会更慢"
  ⇒ `v880-block40` 若在 c1/c7 上掉分，是同一个原因（应先看本包这条）。
* 若 c1 读数 ≈ 5.0（与 B=20 几乎无差）⇒ 派发税模型在 20→40 之间**饱和**，
  则 `v880-block40` 的 c1/c7 也不会掉 ⇒ 那一发的读数干净可用。

''' + COMMON_GATE + '''
## sid

未发。
''')

NOTES_D = '''# v880-block40 —— 真候选：窄轴四格的 blockDim 上限 20 → 40

## 血统

* 父包：`v870-slim-mech`
* 父包内核 `op_kernel/radius.cpp` md5 = `04D9720CD00CDCC59E1D0FC2E75D74BB`（131316 B）—— 本包**逐字节相同**
* 父包 host md5 = `%(hst_md5)s`（%(hst_len)d B）—— 本包只改 **1 行常量 + 注释**
* 本包内核 md5 = `%(krn_md5)s`（与父包相同 ⇒ 本发**零内核变量**）

## 本包唯一变量

`op_host/radius.cpp`，v870 的 **L149**：

```cpp
int32_t cap = wide_axis ? block_dim : 20;      // v870
int32_t cap = wide_axis ? block_dim : 40;      // 本包
```

## 第一道判断题：本算子是不是 MIX？（**答：名义 MIX_AIV_1_0，但 blockDim 计 AIV 块数**）

三种声明在本仓都真机跑过：`AIV_ONLY`（v177）、`MIX_AIC_1_2`（v442）、**`MIX_AIV_1_0`（本血统，v870 kernel L2146）**。

* `KERNEL_TYPE_MIX_AIV_1_0` 的字面含义 = **1 AIV : 0 AIC**（枚举名 `MIX_<核类型>_<AIV数>_<AIC数>`）。
  官方原文（[`docs/research/us_engineering.md`](docs/research/us_engineering.md) L155 抄录）：
  `KERNEL_TYPE_MIX_AIC_1_2` ⇒ "numBlocks=10 ⇒ 10 个 Cube + **20 个 Vector**"；
  同页 `KERNEL_TYPE_AIV_ONLY` ⇒ "numBlocks=10 ⇒ **10 个 Vector 核**"。
  ⇒ 比例 1:1 时 blockDim 就是 AIV 块数；比例 2 AIV : 1 AIC 时才是"写 20 得 40 个 AIV"。
  本包比例 **1 AIV : 0 AIC** ⇒ `SetBlockDim(40)` = **40 个 Vector 块**，正好一台判题机。
  **AGENTS §4.4 那句「MIX 下 blockDim 计 AI Core 数（要 40 个 AIV 块就写 20）」只对 `MIX_AIC_1_2` 成立**，
  对本包的 `MIX_AIV_1_0` 不成立。
* **本仓自己的真机读数已经把这件事钉死了（比枚举名更硬）**：判题机 = **40 个 AIV / 20 个 AIC**，
  而 ① `v870` 这一血统在 c3–c6 上就是 `SetBlockDim(40)`、判题 8/8 Pass **没有报错**；
  ② `v578` 空核探针发的是 **B=48**、判题机读回 9.250 µs。若 blockDim 计的是 **AIC**，这两发都超过物理 AIC 数（20），
  早该撞 AGENTS §4.4 那条「逻辑块数不得超过物理核数」的硬约束。⇒ **blockDim 计 AIV 块数，40 合法。**
* 旁证（两侧夹住）：① `v177` 用 `AIV_ONLY`、`v442` 用 `MIX_AIC_1_2`，两次切换四格 |Δ| 都在噪声里
  ⇒ 声明本身不是性能变量；② 本仓所有 blockDim 扫描（16/20/24/48）都是**直接改 host 的
  `SetBlockDim` 数字**，48 那发直接把 c1 打到 21.50 µs（真机），而判题机只有 40 个 AIV 核
  ⇒ 说明那些数字**就是块数**（若按 AIC 计，48 > 40 会先撞"逻辑块数 > 物理核数"那条硬约束）。
* ⇒ **结论：本包写 40 是合法的满机块数，不会撞 §4.4 那条换算。**

## 为什么 40 从没被测过（历史回放，全部判题机读数）

| 发 | blockDim | c1 | 备注 |
|---|---|---|---|
| v578（空核） | 48 | 9.250 | 派发税斜率 0.121 µs/块 的来源 |
| v579（空核） | 1 | 3.547 | 同上 |
| v584 | 16/20/24/48 扫 | 16 最快 17.660 | 当时的内核还很慢 |
| v596/v598 | 不压核（≈48） | 21.50 | 与 v597/v599 同一内核 |
| v597/v599 | 全压 20 | 9.88 | µs 四格赢、ms 四格输一倍 |
| v616 → v870 | wide_axis 二选一（20 / 满核） | 8.997 | **40 从未出现** |

⇒ 「blockDim 已闭」（AGENTS §0.5 第 2 条）依据的是 16/20/24/48 四点，**40 恰好在 20 与 48 之间且从没读过**；
而 48 的 21.50 µs 极可能是「48 > 40 ⇒ 两波」的波前效应 ⇒ **40 是一波，必须实测**。

## 覆盖范围（别搞错这一条）

`wide_axis = (n >= 8192) || (m > 0 && m*k >= 65536)`（v870 host L148）。

| 格 | wide_axis | m | v870 blockDim | 本包 blockDim | 变了吗 |
|---|---|---|---|---|---|
| c1 | 假（n 小、m·k=2400） | 75 | 20 | **40** | ✅ |
| c7 | 假（同上，fp16） | 75 | 20 | **40** | ✅ |
| c2 | 假 | 20 | `min(40,20)=20` → 20 | `min(40,20)=20` | ❌ |
| c8 | 假 | 20 | 20 | 20 | ❌ |
| c3 | **真**（n≈16384） | ≈1500 | 40 | 40 | ❌ |
| c4 | **真**（n∈[16384,24576)） | 大 | 40 | 40 | ❌ |
| c5 | **真**（n∈[57344,65536)） | ≈5.1e3 | 40 | 40 | ❌ |
| c6 | **真**（m·k ≥ 65536） | 大 | 40 | 40 | ❌ |

⚠️ 所以「我们每一格都在只用半台机器」**只对 c1/c7 成立**（6/8 格早已用满 40 块；c2/c8 是被 m 本身限住的）。

## 安全性（blockDim 变大后会不会算错）

1. **查询切分**：v870 kernel L2031-2032 `q0 = m*bid/bn`、`q1 = m*(bid+1)/bn`，**比例切分、与 bn 无关**；
   L2033-2035 `if (q0 >= q1) return;` ⇒ 块数多于查询数时多出来的块**立刻返回**，不写任何槽。
2. **无跨核通信**：全文件**没有一次 `SyncAll` 调用**（只有注释提到），`workspace = 0`
   ⇒ 不存在"逻辑块数配错 ⇒ 多轮调度插错同步 ⇒ 卡死"（AGENTS §4.4 那条硬约束）的前提。
3. **慢路（缓存行相位）**：L2050-2127 的两行吸附/接缝行逻辑，`bid == 0` / `bid == bn-1` 两端都按 `bn` 现算，
   且 L2125-2127 有"两段都空 ⇒ return"。
4. ⇒ 代码上**没有**按 20 写死的假设；`qs0/qs1`、`nc`（cells 臂的 `ticket = cell*m/nc`）、`nc` 的 40/80 分档
   全部与 `blockDim` 无关（`nc` 只看 `n`）。

## 门禁（四道，全部跑过 ⇒ 见下「实测门禁」）

```
python -X utf8 -B build\\_golden_cmp.py v870-slim-mech v880-block40
python -X utf8 -B build\\_suite_cells.py v880-block40
python -X utf8 -B build\\_suite_vec.py v880-block40
python -X utf8 -B build\\_prefire_check.py ops\\radius\\v880-block40
```

⚠️ **诚实说明**：`_golden_cmp`/`_suite_*` 用的驱动（`build/research/2dtile/drv.cpp`）**自己定 `bn`**
（`a.q0 = c.M * bid / bn`），本包只改 host ⇒ 这四个门禁对"blockDim 变了输出是否不变"**是空门**
（内核逐字节相同，必然 8/8）。真正的 blockDim 不变量检查用
`build/floorc3/bn_sweep.py`：同一内核在 `bn ∈ {1,2,3,7,16,20,24,40,48,75,97}` 上逐字节比对，
**这才是本包唯一新风险的直接证据**。

## 预期（`[UNVERIFIED]`，本机无 NPU/CANN）

| 格 | v870 读数 | 预期 | 依据 |
|---|---|---|---|
| c1 | 8.997 | **6.5 ~ 9.5**（大概率偏高） | 派发税 +0.121×20 ≈ +2.4 µs；但每核查询数 3.75 → 1.875，每核固定成本减半 ⇒ 两项部分抵消 |
| c7 | 9.450 | 同上 | 同形状 |
| c2/c3–c6 | — | **逐字节不变** | 本包对它们不改 blockDim |

## 判据（预登记，照 lead 的原文）

* c1/c7 上出现 **≥1.3× 提速** ⇒ 半台机器是最大的单点荒废，这条要作为主线继续挖（再试 30/36/40 附近）。
* 几乎无变化（|Δ| < 1.4 µs 噪声带）⇒ 「B=20 已是 µs 格最优」，本条永久关闭。
* 变慢 ⇒ 派发税模型成立，40 这条路关死，**同时反证 `v878-entryfloor-bigblock` 的预测**（那边应读 ≈8.4）。

## 净字节

内核 131316 B（md5 不变）、`radius_tiling.h` 1562 B、`tiling_key_radius.h` 322 B 逐字节不变；
host 只多出注释：见下「实测门禁」里打印的净字节。
⇒ **净增量只有注释字节**（理论上可以做到 0，但注释是给下一炮/评审看的，留着）。

## sid

未发。
'''

PKGS = [
    ('v878-entryfloor', probe_kernel(PROC_RET), BASE_HST, lambda md: notes_env('v878-entryfloor', NOTES_A)),
    ('v878-entryfloor-slimhost', probe_kernel(PROC_RET), host_slim(), lambda md: notes_env('v878-entryfloor-slimhost', NOTES_B)),
    ('v878-entryfloor-bigblock', probe_kernel(PROC_SYNC), host_pin40(), lambda md: notes_env('v878-entryfloor-bigblock', NOTES_C)),
]


# --------------------------------------------------------------------------
# kernel 全文编译检查（自写 shim；`_suite_vec` 从不编译 Process / radius() 入口）
# --------------------------------------------------------------------------
CAST_PATCH = r'''
// ---- [floorc3 补] shim2dt.h 只给了 half<->float 两个 Cast；v870 的 qblk>0 分支还用
//   int32<->int64（kernel L1567/1569/1571）。这里只补**声明**：-fsyntax-only 不需要定义。
namespace AscendC {
inline void Cast(LocalTensor<int64_t> dst, const LocalTensor<int32_t> &src, RoundMode rm, int32_t count);
inline void Cast(LocalTensor<int32_t> dst, const LocalTensor<int64_t> &src, RoundMode rm, int32_t count);
inline void Cast(LocalTensor<int32_t> dst, const LocalTensor<float> &src, RoundMode rm, int32_t count);
inline void Cast(LocalTensor<float> dst, const LocalTensor<int32_t> &src, RoundMode rm, int32_t count);
}  // namespace AscendC
'''

SHIM_HEAD = r'''// [floorc3] kernel 全文编译用的最小 shim（只够让 Process()/radius() 被类型检查）
//   `half` 由下面 shim2dt.h 的 `AscendC::half` 提供（不要在这里另 typedef，否则二义）。
#include <cstdint>
typedef void *GM_ADDR;
#ifndef __gm__
#define __gm__
#endif
#ifndef __aicore__
#define __aicore__
#endif
#ifndef __global__
#define __global__
#endif
static const int KERNEL_TYPE_MIX_AIV_1_0 = 3;
static const int KERNEL_TYPE_AIV_ONLY = 1;
#define KERNEL_TASK_TYPE_DEFAULT(x) ((void)0)
#define REGISTER_TILING_DEFAULT(T) static_assert(sizeof(T) > 0u, "tiling")
#define GET_TILING_DATA_WITH_STRUCT(T, var, tiling) T var {}; (void)(tiling)
namespace AscendC {
inline uint32_t GetBlockNum() { return 40u; }
inline uint32_t GetBlockIdx() { return 0u; }
inline void SyncAll() {}
inline void PipeBarrier() {}
}  // namespace AscendC
'''


def compile_kernel(name, text):
    """把 kernel 文本（去掉 #include 行）拼进 TU 全文编译，显式实例化 float/half。"""
    body = []
    for ln in text.split('\n'):
        s = ln.strip()
        if s.startswith('#include'):
            continue
        body.append(ln)
    sim = []
    with io.open(SHIM2DT, 'r', encoding='utf-8', newline='') as f:
        for ln in f.read().split('\n'):
            if ln.strip().startswith('#include'):
                continue
            sim.append(ln)
    tu = (SHIM_HEAD
          + '\n// ---- 下面这段来自 build/research/2dtile/shim2dt.h（真语义 UB/内在 shim）----\n'
          + '\n'.join(sim) + '\n'
          + CAST_PATCH
          + '\n' + BASE_TIL + '\n'
          + '\n'.join(body)
          + '\n\ntemplate void radius<float>(GM_ADDR, GM_ADDR, GM_ADDR, GM_ADDR, GM_ADDR, GM_ADDR, GM_ADDR);\n'
          + 'template void radius<half>(GM_ADDR, GM_ADDR, GM_ADDR, GM_ADDR, GM_ADDR, GM_ADDR, GM_ADDR);\n')
    if not os.path.isdir(FLOOR):
        os.makedirs(FLOOR)
    tu_p = os.path.join(FLOOR, '_tu_%s.cpp' % name)
    wr(tu_p, tu)
    cmd = [GXX, '-std=c++17', '-fsyntax-only', '-w', tu_p]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    ok = (p.returncode == 0)
    print('  [kernel 全文编译] %-28s %s' % (name, 'PASS' if ok else 'FAIL rc=%d' % p.returncode))
    if not ok:
        errs = [l for l in (p.stderr or '').splitlines() if 'error:' in l]
        print('      （错误 %d 条，前 12 条）' % len(errs))
        for ln in errs[:12]:
            print('      ' + ln)
    return ok


def compile_host(name, pkgdir):
    src = os.path.join(pkgdir, F_HST)
    cmd = [GXX, '-fsyntax-only', '-std=c++17', '-w', '-I', STUB, '-I', pkgdir, src]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    ok = (p.returncode == 0)
    print('  [host 语法]       %-28s %s' % (name, 'PASS' if ok else 'FAIL rc=%d' % p.returncode))
    if not ok:
        for ln in (p.stderr or '').splitlines()[:20]:
            print('      ' + ln)
    return ok


def main():
    base_total = (len(BASE_KRN.encode('utf-8')) + len(BASE_HST.encode('utf-8'))
                  + len(BASE_TIL.encode('utf-8')) + len(BASE_KEY.encode('utf-8')))
    print('父包 v870-slim-mech 四文件合计 = %d B' % base_total)
    print('父包 md5: kernel=%s host=%s' % (md5s(BASE_KRN), md5s(BASE_HST)))
    print()
    allok = True
    rows = []
    for name, krn, hst, notes_fn in PKGS:
        pkgdir = os.path.join(OPSR, name)
        if os.path.isdir(pkgdir):
            assert name in (p[0] for p in PKGS), name
            shutil.rmtree(pkgdir)
        md = {'hst_md5': md5s(hst), 'hst_len': len(hst.encode('utf-8')),
              'krn_md5': md5s(krn), 'krn_len': len(krn.encode('utf-8'))}
        wr(os.path.join(pkgdir, F_KRN), krn)
        wr(os.path.join(pkgdir, F_HST), hst)
        wr(os.path.join(pkgdir, F_TIL), BASE_TIL)
        wr(os.path.join(pkgdir, F_KEY), BASE_KEY)
        wr(os.path.join(pkgdir, 'NOTES.md'), notes_fn(md))

        # CRLF = 0 + 控制字符体检（AGENTS §7 坑 1b/1c）
        for rel in (F_KRN, F_HST, F_TIL, F_KEY, 'NOTES.md'):
            with io.open(os.path.join(pkgdir, rel), 'rb') as f:
                raw = f.read()
            crlf = raw.count(b'\r\n')
            ctrl = [b for b in raw if b < 0x20 and b not in (9, 10)]
            if crlf or ctrl:
                print('  !! %s/%s CRLF=%d 控制字符=%d' % (name, rel, crlf, len(ctrl)))
                allok = False
        total = sum(os.path.getsize(os.path.join(pkgdir, r))
                    for r in (F_KRN, F_HST, F_TIL, F_KEY))
        rows.append((name, total, total - base_total, md5s(krn), md5s(hst)))
        print('%s  四文件 %d B（净 %+d B）  kernel md5=%s' % (name, total, total - base_total, md5s(krn)))
        if not compile_kernel(name, krn):
            allok = False
        if not compile_host(name, pkgdir):
            allok = False
        print()
    print('（附）父包 v870-slim-mech 的**真内核**全文编译（不是包，只是证明 shim 能吃掉 131 KB 的 CORE 段）')
    if not compile_kernel('v870-slim-mech(base)', BASE_KRN):
        allok = False
    print()
    print('=' * 78)
    for name, total, d, km, hm in rows:
        print('%-28s %8d B   净 %+7d B   kernel=%s host=%s' % (name, total, d, km, hm))
    print('=' * 78)
    print('RESULT:', 'PASS' if allok else 'FAIL')
    return 0 if allok else 1


if __name__ == '__main__':
    sys.exit(main())
