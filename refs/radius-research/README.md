# 04 Radius 判题取证与向量规约复核

2026-11-17，北京时间。研究覆盖既有提交、现有内核源码和 CANN 9.0.0 接口。17 条判题记录按 submission ID 只读查询，全部为 `judge_revision=0`。向量实验仅改变临时模拟器中最大值的写入位置，输入、参考输出和被测内核保持一致。

## 1. 向量路径存在可复现的规约步长错误

`v117b` 和 `v133` 每 64 个候选点做一次 `WholeReduceMax`。两者都使用默认 `ORDER_VALUE_INDEX`，`dstRepStride=1`。CANN 文档规定，这个模式的目的步长单位为两个元素的字节数。对 `float`，第 `r` 次 repeat 的最大值位于 `gg[2*r]`，索引位于 `gg[2*r+1]`。内核实际读 `gg[8*r]`。在该地址仍位于本次规约输出内时，读到的是第 `4*r` 组的最大值，超出有效输出后则读到本次调用未写入的位置。 [CANN 9.0.0 WholeReduceMax](https://www.hiascend.com/doc_center/source/zh/canncommercial/900/API/ascendcopapi/atlasascendc_api_07_0079.html) · [v117b 调用与读取](../../ops/radius/v117b-vec-suffix/op_kernel/radius.cpp#L338) · [v133 调用与读取](../../ops/radius/v133-vecsync/op_kernel/radius.cpp#L341)

以 4 次 repeat 为例，正确写入的最大值偏移为 `0, 2, 4, 6`，而内核读取 `0, 8, 16, 24`。若只有第 2 组含命中，最大值写到了偏移 2。偏移 8 若读到零，整组 64 点就会被跳过，后续逐点复核无从补回这些点。仓库桩恰好也按 `8*r` 写最大值，所以原对拍覆盖了算法流程，却消除了这个 API 差异。 [向量桩](../../build/vec_shim.h#L119)

| 原内核 | 仓库桩 | 按文档放置最大值 | 历史设备用例 1 |
|---|---:|---:|---|
| v117b | 0 / 645 不一致 | 164 / 645 不一致 | WA，1529/1600 |
| v133 | 0 / 645 不一致 | 164 / 645 不一致 | WA，1529/1600 |

复现命令为 `python refs/radius-research/reproduce_vector_layout.py`，需要 g++ 和现有 `build/vec_shim.h`。脚本只建临时编译目录。对拍中的 164 是失败检查次数，含不同核数的重复检查。该实验复现了漏报和顺序错位，尚不能把设备上的全部失配归给这一项。v117b 另有等号边界问题，`clamp(r²-d²,0,1) > 0` 会跳过 `d²==r²`。现有贴边用例只有 4 个参考点，低于向量分派的 256 点门槛。v133 使用放宽预筛和精确复核，仍保留了规约读取步长错误。 [复现脚本](reproduce_vector_layout.py) · [本地贴边用例](../../tools/radius_hostsim_vec.py#L491)

## 2. 用例 2 的匹配率能约束分母，不能确定 shape

表中 CANNJudge testcase ID 固定。用例 1 为 `6af1ca066bd0f9be379a6c89`，用例 2 为 `6af1ca076bd0f9be379a6c8d`。分数由 API 返回的小数化为既约分数，误差小于 `1e-12`。公开元数据可核对用例 ID，没有给出 shape 或属性。 [题目快照](../../data/prob_6af1ca066bd0f9be379a6c84.json#L28) · [历史提交 ID](../../ops/radius/SHOTS.md)

| 变体 | 用例 1 | 用例 2 |
|---|---:|---:|
| v111 | 1 | 31/80 |
| v114 | 1 | 83/160 |
| v116 | 1 | 69/160 |
| v118 | 1 | 31/80 |
| v120 | 1 | 61/160 |
| v128 | 1 | 53/160 |
| v117b | 1529/1600 | Skipped |
| v115 | 1 | 7/10 |
| v133 | 1529/1600 | Skipped |
| **v135** | **697/1600** | **Skipped** |
| v125 | 1 | 77/160 |
| v142 | 1 | 61/160 |
| v148 | 1 | 1/5 |
| v150 | 1 | 3/10 |
| v151 | 1 | 27/160 |
| v134 | 1 | 7/16 |
| v153 | 4493/4800 | Skipped |

在 `precision = matched / (2·M·K)` 且每个用例各次输出长度固定的前提下，既约分母的最小公倍数整除真实元素数。用例 1 的 17 条有效记录给出下界 4800，用例 2 的 13 条给出下界 160。用例 2 的 `2·M·K=4800` 与读数相容，160、320 等也相容。既有台账曾借奇偶性从“排除 2400”跳到“确定 4800”，这一步缺少独立的 shape 证据。早期笔记提到 8 位诊断，但其笔记中的 dtype 与后来的推断相冲突，不能拿它给这一轮倒算补证。 [整数输出的官方判定设置](../cannjudge-platform/功能参考-08-算子题目创建.md#L201) · [旧推导](../../ops/radius/LEDGER.md#L284) · [早期诊断记录](../../ops/radius/v42-localj/NOTES.md)

### 按一次判题分别记账

令 `E=M·K`，`g_q` 是查询 q 的参考命中数，`G=Σg_q`。以下公式要求输出按查询独占槽位、前缀写有效索引并以成对的 `-1` 补尾，且已确认诊断分支执行。

| 输出形式 | 一次判题内可推出的量 |
|---|---|
| 全空 `(-1,-1)` | `G/E = 1-p` |
| 全填 `(q,-2)` | `G/E = 2p`。v142 若执行该分支，则该次为 **76.25%**。只有独立确认 `E=2400` 后，才可写成 1830 槽 |
| 前 L 槽为 `(q,-2)`，尾部为 `(-1,-1)` | `2Ep = Σ[min(L,g_q) + 2·(K-max(L,g_q))]`。一条读数通常对应多种填充分布 |

v135 的扫描函数无条件写入前 `min(10,K)` 个标记槽。官方记录 `6afb6fa36bd0f9be3730ceb6` 的 `0.435625` 出现在用例 1。即使暂取 `M=75,K=32`，此时只得到 2091 个匹配元素。35 个查询各命中 32、1 个命中 25、1 个命中 1、38 个全空时，`G=1146`。17 个各命中 24、57 个各命中 23、1 个命中 9 时，`G=1728`。两组都产生恰好 2091 个匹配元素。所以“用例 1 平均约 23 个命中”也依赖填充分布假设。 [v135 扫描函数](../../ops/radius/v135-fillprobe10/op_kernel/radius.cpp#L116)

普通内核的单查询匹配元素数为 `min(a,g) + j_match + 2·(K-max(a,g))`。其中 `a` 是本方填充数，`j_match` 只数两侧都填了且参考索引相同的位置。即使知道参考总填充数，也需要两侧逐查询填充的重合情况才能反解 `j_match`。v84 和 v89 的匹配率相差 `0.13125`。逐行比较可见，v89 把逐查询补尾改为先刷本核整段再覆盖命中，在 CPU 顺序语义下等价，设备写回顺序和编译产物有差别。这个对照说明跨提交读数无法直接配对，无法从中估计随机方差或确定差异来自输入重采样。 [v84 补尾](../../ops/radius/v84-suffixwin/op_kernel/radius.cpp#L176) · [v89 预填充](../../ops/radius/v89-memsetfirst/op_kernel/radius.cpp#L176)

## 3. 批次窗口与属性门控

| 既有记录 | 源码和读数能支持的结论 |
|---|---|
| v142 用例 1 Pass | 该内核的 `by>1` 分支将整行参考索引写成 `-2`，合法参考输出不会逐位相等。用例 1 的运行路径未进入该分支，正常执行且 `M,K>0` 时可推出 `by≤1`。用例 2 WA 本身不能证明它进入了该分支。 |
| v125 / v134 / v111 / v148 | 切窗取决于 `ignoreSame`。先确认属性值才能把读数归给闭合窗、按 x 查批或按 y 切 x。 |
| v151 用例 2 为 27/160 | `by>1` 才用按 y 定批的闭合窗，其余走全量。它提供了该实现未通过的证据。 |
| v150 用例 2 为 3/10 | 与 v115 对比，修改涉及 fp16 路径的逐级舍入及阈值舍入。缺少同一输入的对照，单次下降不能单独确认 dtype 或参考计算精度。 |
| v153 用例 1 为 4493/4800 | 同时改了闭合窗、全局剔除和标量预筛。本地严格入口对拍符合公开题面，但设备差异仍需分离批边界和设备执行。 |

[v142 门控](../../ops/radius/v142-bygatedfull/op_kernel/radius.cpp#L122) · [v134 门控](../../ops/radius/v134-closedlocal/op_kernel/radius.cpp#L269) · [v151 门控](../../ops/radius/v151-closedby/op_kernel/radius.cpp#L272) · [v150 数值路径](../../ops/radius/v150-fp16arith/op_kernel/radius.cpp#L125) · [v153 记录](../../ops/radius/v153-batch-prefilter/NOTES.md)

以下两个固定输入可以把窗口和剔除分别隔离。第一个输入使用两个已经对齐的批，第二个显式开启剔除来区分全局号和局部号。

| 条件 | 闭合窗或全局剔除 | 后缀窗或批内剔除 |
|---|---|---|
| `x=[(9,9),(0,0),(0.5,0)]`，`y=[(0,0)]`，`px=[0,1,3]`，`py=[0,1,1]`，`r=1,K=2,ign=false` | 查询 0 两槽都空 | 查询 0 返回 j=1,2 |
| x、y 各 5 个原点，`px=[0,2,5]`，`py=[0,1,5]`，`r=1,K=3,ign=true`，两边均使用闭合窗 | 查询 2 跳过 j=2，返回 j=3,4 | 查询 2 跳过 j=3，返回 j=2,4 |

公开题面要求禁止跨批，并要求开启 `ignore_same_index` 时按全局索引剔除。要裁定平台用例 2，所缺的观测是同一组失败输入的 `px/py`、shape、属性和首个差异槽对应的参考输出，或者官方对批数不同时参考行为的说明。当前记录能定位向量版的接口错误，也能排除若干错误的统计推导，用例 2 的实际首错和设备提速仍待验证。 [公开题面](../../data/statements.md#L242) · [既有严格入口对拍](../../tools/contract_oracle.py#L665)

## 判题读数复核方式

在仓库根目录运行以下 PowerShell。它读取既有 submission ID，只访问各自的判题记录，按 testcase ID 分组。

```powershell
@'
from collections import defaultdict
from fractions import Fraction
from math import lcm
from pathlib import Path
import re
import sys
sys.path.insert(0, 'tools')
import cannjudge

shots = Path('ops/radius/SHOTS.md').read_text(encoding='utf-8')
ids = re.findall(r'ops/radius/([^\x60]+)\x60 .*?"submissionId": "([0-9a-f]{24})"', shots)
if all(sid != '6afbb7796bd0f9be378ec8f2' for _, sid in ids):
    ids.append(('v153-batch-prefilter', '6afbb7796bd0f9be378ec8f2'))
denominators = defaultdict(list)
for name, sid in ids:
    result = cannjudge.request('GET', '/api/submissions/' + sid)
    for row in result['result'][:2]:
        status = row['testcase_status']
        p = row['precision_ratio']
        f = Fraction(p).limit_denominator(8_000_000)
        assert abs(float(f) - p) < 1e-12
        case = row['testcase_id']
        print(name, sid, case, result['judge_revision'], status, f)
        if status in ('Pass', 'Wrong Answer'):
            denominators[case].append(f.denominator)
for case, values in denominators.items():
    print(case, len(values), lcm(*values))
'@ | python -
```
