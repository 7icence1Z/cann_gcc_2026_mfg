# -*- coding: utf-8 -*-
import io, sys
sys.stdout.reconfigure(encoding='utf-8')
Q = r'D:\cann_gcc_2026_mfg\ops\radius\v327-vecgate3\NOTES.md'
t = io.open(Q, 'rb').read().decode('utf-8')
assert '\r' not in t

old = '| C6 | 尾块**最后**处理（`v133` 是**最先**） | **改回尾块先处理** | §8.6 |'
new = ('| C6 | 尾块**最后**处理（`v133` 是**最先**） | **保持尾块最后**（曾想改成最先，见 §8.7 —— 那会破坏 `!seg` 的升序语义） | §8.7 |')
assert t.count(old) == 1
t = t.replace(old, new)

add = '''
### 8.7 一处自己抓住的语义自伤：块序必须升序（尾块最后）

`v133` 的尾块先处理是**安全的**，因为它的结构是"先物化整段平面（`np` 宽），再按升序扫"——
尾块只是**物化阶段的迭代序**，不影响扫的次序。
本包是**边搬边扫**（每块的平面只有 `VEC_CH` 宽，扫完就覆盖），所以"尾块先处理"会直接把
**命中列表的写入次序**变成 `[fullEnd, n) ++ [0, fullEnd)` —— 而 `!seg` 的语义是 `[0, n)` **一次升序**（`v325` 已证），
逐字节比较立刻不等 ⇒ 用例 1/4/6 三个格必 WA。**已改回 `base = it * VEC_CH`（升序，尾块最后）**。
尾块"残留通道"的风险与次序无关，由每块 `Duplicate(c*, 1e30f)` 兜住：未覆盖通道 `d2 = inf ⇒ 指示 = 0 ⇒ 门必关`。

**这条同时是一条纪律**：把 `v133`（或任何老包）的某个写法搬进新结构之前，先问一句
**"它在老结构里承担的是什么角色"** —— 迭代序、物化序、扫描序在这类 kernel 里是三件不同的事。

**另记**：`inf` 只在 `r2` 本身接近 `float` 上限时才可能让 `-inf + r2s` 变 `NaN`（`NaN > 0` 为假 ⇒ 漏开门），
当前判题输入不可能触发；若将来出现 `r2 ≥ 3.4e38`，就在 `r2s` 上夹一个上限。
'''
t = t.rstrip('\n') + '\n' + add
io.open(Q, 'wb').write(t.encode('utf-8'))
print('NOTES 字节 =', len(t.encode('utf-8')))
