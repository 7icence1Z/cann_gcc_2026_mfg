# -*- coding: utf-8 -*-
"""v18 = v12 + **批内窗口**（唯一改动，2 行 + clamp）。

依据（`data/prob_6af1ca066bd0f9be379a6c84.json` 的 desc，权威规格原文）：
   · "按 j = **x 批内起始序号**升序扫描"
   · "**批内**按 x 扫描序（升序）截断"
   · 禁止事项："**禁止跨 batch 配对**"

⇒ 查询 i（属于 y 的第 b 批，b 由 ptr_y 决定）的候选窗口是 [ptr_x[b], ptr_x[b+1])，
  不是我从 v12 起用的全量 [0, N)。

为什么用例 1 的 Pass 不会受影响（逐位）：
  单批时 ptr_x = [0, N]，b = 0 < bx = 1 ⇒ xb = px[0] = 0、xe = px[1] = N，
  与 v12 的 `xb = 0; xe = a.n` **完全相同**，用例 1 的代码路径一字未变。

为什么这才是"我填得比 golden 多"的原因（v16 探针读数）：
  跨批扫描会把我扫到别的 batch 的点也写进槽位，golden 不允许 ⇒ 我填得多、且位置不同，
  与"v15 的对上数低于 2×golden空槽数"的代数结论一致。
"""
import shutil
from pathlib import Path

SRC = Path(r'ops\radius\v12')
DST = Path(r'ops\radius\v18')
if DST.exists():
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

p = DST / 'op_kernel' / 'radius.cpp'
s = p.read_text(encoding='utf-8')

old = """        // [v12] golden 的实现是朴素 numpy 全量扫，**完全不用 ptr_x/ptr_y**：
        //     d2 = ((x - y[i]) ** 2).sum(-1); idx = np.nonzero(d2 <= r*r)[0][:k]
        // 依据链：
        //   * v07 把窗口右端从 ptr_x[b+1] 改成 N，失配 199 -> 13 ⇒ golden 确实跨批扫描，
        //     题面「禁止跨 batch 配对」在 golden 里只是意图；
        //   * v11 把批号查找改成 searchsorted(side='left') 语义，**一位不差（完全 no-op）**
        //     ⇒ 只要 golden 用到 ptr 来找窗口起点，边界 query 的结果必然变化 ⇒ 它压根没用 ptr。
        //   * 全量扫对「精度 / 判据贴边 / 批归属」全部不敏感，与 v08/v09/v10/v11 全部无效一致。
        const int64_t xb = 0;
        const int64_t xe = a.n;"""
assert old in s, 'v12 window block'
new = """        // [v18] 权威规格（data/prob_*.json 的 desc 原文）：
        //     「按 j = x 批内起始序号升序扫描」「批内按 x 扫描序截断」「禁止跨 batch 配对」
        //   ⇒ 查询 i 属于 y 的第 b 批（b 由 ptr_y 单调推进得到），候选窗口是 x 的第 b 批
        //     [ptr_x[b], ptr_x[b+1])。单批时 ptr_x = [0, N]，与 v12 的 [0, a.n) 逐位相同。
        //   b >= bx（y 的批比 x 多）时该 y 批没有对应 x 批 ⇒ 空窗口、无命中。
        int64_t xb = 0;
        int64_t xe = 0;
        if (b < a.bx) {
            xb = a.px[b];
            xe = a.px[b + 1];
        }"""
s = s.replace(old, new, 1)
p.write_text(s, encoding='utf-8', newline='\n')
print('v18 written,', len(s.encode('utf-8')), 'bytes')
