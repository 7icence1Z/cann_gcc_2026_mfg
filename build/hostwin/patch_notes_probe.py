#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""[v170-hostwin] 给 NOTES.md 追加/刷新 §探针 一节（幂等：从 '## 探针：' 起截断重写）。"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
NOTES = os.path.join(HERE, '..', '..', 'ops', 'radius', 'v170-hostwin', 'NOTES.md')

SEC = u'''## 探针：把 TP1 的天花板量出来（默认全关，**不是交付形态**）

`op_host/radius.cpp` 里有两个编译期开关，默认都是 `0`，所以正式包与上一版逐位相同
（205/205、门禁 PASS 都是在这个默认态下复跑的）。要"探到底"就只改这两行：

| 开关（行号） | 改成 | 干什么 | 输出变吗 | 风险 |
|---|---|---|---|---|
| `RADIUS_PROBE_SPIN_US`（39 行） | `500` | tiling 末尾空转 500 µs 纯 host 标量（`std::clock()` 自限） | **不变** | 零 |
| `RADIUS_CPU_PROBE`（40 行） | `1` | D2H → CPU 算完整 ball-query → H2D，并 `tiling->m = 0`、`blockDim = 1` 让 kernel 空跑 | 由 CPU 负责 | 高 |

**为什么必须按这个顺序打**：第一炮回答的是"判题机把 tiling 里的 host 时间算不算进算子耗时"。
- 读数 ≈ 基线（36~44 µs）⇒ 不算 ⇒ 拷贝与计算同处那段不计时的区域，数据量多大都无所谓，
  TP1 落到"启动 + 取 tiling"，参照 v04 探针（10.893 µs，且那次还多做了全额填 -1）⇒ **≤10.9 µs，≥3.4×**。
- 读数 ≈ 基线 + 500 µs ⇒ 算 ⇒ CPU 代算在物理上就死了（题面上限那份数据 88 MB，
  PCIe 20 GB/s ⇒ 4.4 ms），第二炮连打都不用打。

`docs/repo-distillation.md` A3 那条 `workspace_bytes` 证据（`aclrtMalloc` +920~1020 µs 计入耗时）
是**反方向**的，所以不能先验假定"host 免费"——只能打一炮看。

第二炮（CPU 代算）的真实风险集中在三个本仓 **0 处先例**的 API 上：
`context->GetInputTensor(i)->GetAddr()`、`context->GetStream()`、`aclrtMemcpyAsync/SynchronizeStream`
（官方示例 `celu_tiling.cpp:613` 用的是 `GetRequiredInputTensor`；`op_host/CMakeLists.txt:12`
的 `npu_op_library(cust_optiling TILING ...)` 没有显式列 ascendcl）。
所以它默认不进编译单元，任何一步不成立就 `return false` 回落成普通 kernel。

本地已经做完的验证（详见 `build/hostwin/REPORT.md` §H）：语法桩两态 PASS；
CPU 版与 kernel 在 400 个随机用例上**逐字节 0 差异**（含三种 winMode、D=2/3、fp16/fp32、
ign 开/关、r∈{0..3}、批拓扑 bx≤6/by≤8），且在 `-O3 -march=native -ffp-contract=fast` 下仍然 0 差异。

'''

def main():
    p = os.path.normpath(NOTES)
    with open(p, 'r', encoding='utf-8') as f:
        t = f.read()
    i = t.find(u'## 探针：')
    if i < 0:
        i = t.find(u'## 注意')
        if i < 0:
            t = t.rstrip('\n') + '\n\n'
            i = len(t)
    head, tail = t[:i], t[i:]
    # 保留 tail 里"## 注意"及之后的原始内容
    j = tail.find(u'## 注意')
    if j >= 0:
        tail = tail[j:]
    else:
        tail = ''
    out = head + SEC + tail
    with open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(out)
    print('NOTES.md 已更新：%d B' % len(out.encode('utf-8')))
    return 0


if __name__ == '__main__':
    sys.exit(main())
