# -*- coding: utf-8 -*-
"""在 v21 基础上做两个对照：切批模式下的剔除规则。

v21 = 切批 + 批内对角线剔除 (j-xb)==(i-yb) ⇒ 用例 2 = 0.525（至今最好）
  v22 = 切批 + **完全不剔除**        ⇒ 判断"剔除"这一步到底该不该有、以及是不是剔除过头
  v23 = 切批 + **全局 j==i 剔除**    ⇒ 判断剔除判据该用全局序号还是批内序号
三者只差剔除判据，其余（窗口、r²、firstK）逐位相同 ⇒ 读数可直接比大小。
"""
import shutil
from pathlib import Path

BASE = Path(r'ops\radius\v21')


def clone(name):
    dst = Path(r'ops\radius') / name
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(BASE, dst)
    return dst


# ---- v22：切批 + 不剔除
d = clone('v22')
k = d / 'op_kernel' / 'radius.cpp'
s = k.read_text(encoding='utf-8')
old = '    args_.seg = (td.ignoreSame != 0u);'
assert old in s
s = s.replace(old, old + '\n    // [v22] 切批模式下**不剔除**：只切批，不剔对角线\n'
                          '    args_.ignSame = false;', 1)
k.write_text(s, encoding='utf-8', newline='\n')

# ---- v23：切批 + 全局序号剔除（yb 归零 ⇒ (j-xb)==(i-0) 里 xb 仍生效，所以单独改判据）
d = clone('v23')
k = d / 'op_kernel' / 'radius.cpp'
s = k.read_text(encoding='utf-8')
old_yb = '        const int64_t yb = a.seg ? a.py[b] : 0;'
assert old_yb in s
s = s.replace(old_yb, '        // [v23] 剔除判据用全局序号：yb 置 0 后 (j-xb)==(i-0) 仍带 xb，\n'
                      '        //   所以这里把 xb 也归零由 segOff 单独控制。\n'
                      '        const int64_t yb = 0;', 1)
# 让判据退化成 j == i：需要 xb 参与判据但不参与窗口 ⇒ 加一个 segOff
old_xb = '"""[v23 window]"""'
s = s.replace('        if (a.seg) {\n            if (b < a.bx) {',
              '        int64_t segOff = 0;   // [v23] 判据里的批内偏移，置 0 即退化为全局 j==i\n'
              '        if (a.seg) {\n            if (b < a.bx) {', 1)
s = s.replace('            } else {\n                xb = 0;\n                xe = 0;\n            }\n        }',
              '            } else {\n                xb = 0;\n                xe = 0;\n            }\n'
              '            segOff = xb;\n        }', 1)
s = s.replace('RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x,',
              'RadiusScanQuery<DD, FP16>(i, segOff, xe, 0, a.x,', 1)
k.write_text(s, encoding='utf-8', newline='\n')

for name in ('v22', 'v23'):
    n = Path(r'ops\radius') / name / 'NOTES.md'
    n.write_text(n.read_text(encoding='utf-8') + """

---

## %s 探针声明（切批模式的剔除判据对照）

### 预期

- **用例 1：Pass 1.0，逐位不变。** 三个变体在 ign=false 时走的是同一条全量窗路径（v12 已 Pass 的那条）。
- **用例 2：** 以 v21 的 **0.525** 为基准，三个变体只差"剔除这一步"：
  - v22（不剔除）读数 **> 0.525** ⇒ golden 在切批模式下根本不剔对角线，剔除过头了；
  - v22 读数 **< 0.525** ⇒ 剔除是必须的，v21 的判据方向对，只是还差细节；
  - v23（全局 j==i）读数 **> 0.525** ⇒ 判据该用全局序号而非批内序号。

### 读法

只看用例 2 的 precision 相对 0.525 往哪边动（**不看分数**，分数受 tbest 波动影响）。
三者读数都在 0.5–0.7 之间说明"切批 + 剔除"还缺一个正交因素（最可能是批内 K 截断或距离判据），
那就要停下来换思路，而不是继续微调剔除规则。
""" % name, encoding='utf-8')

print('v22 / v23 written')
