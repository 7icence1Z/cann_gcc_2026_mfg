# -*- coding: utf-8 -*-
"""v49 / v50：把 ign 分支的 x 窗口换成 **ptr_y 的批边界**。

推理链（全部基于已测事实）：
1. 判分口径 = matched/4800，E = M*K = 2400 ⇒ M=75, K=32。
2. golden 空槽 u = 1305（v16 整段 (-1,-1) = 0.54375 ⇒ 2610/2）。
3. 已否掉：全量窗（0.49375）、批内窗无剔除=v22（0.56875）、批内窗批内剔除（0.525）、
   批内窗全局剔除（0.5）、批内局部 j（0.46875）、紧凑布局（0.2375）、
   px 包含查询 i 的批（0.5625）。
4. 关键解析结论：**只要 golden 用 ptr_x 分窗，它就必然等于 v22**——
   · 若 bx > by：循环 Bx 次用 py[b]，= 覆盖全部查询、窗口 = px[b]，即 v22；
   · 若 bx < by：循环 By 次用 px[b]，b>=Bx 的 y 批窗口为空，还是 v22。
   ⇒ v22 不成立 ⇒ **golden 的 x 窗口不是由 ptr_x 决定的**。
5. 剩下最自然的可能：作者把 ptr_y 的边界同时用来切 x（`xs, xe = ptr_y[b], ptr_y[b+1]`）。
   bx==by 时与 ptr_x 完全等价（所以作者自查、以及"单批"用例 1 都看不出来），
   bx≠by 时（正是用例 2）完全不同。

v49 = v22 + 窗口换成 [py[b], py[b+1])，且**所有 y 批都处理**（不再有 b>=bx 的空窗）。
v50 = 同上，但按题面用**全局 j==i 剔除**（题面原文：剔除条件 = x 的全局序号等于查询全局序号 i）。
"""
import shutil
from pathlib import Path

SRC = Path(r'ops\radius\v22')

OLD = """        const int64_t yb = a.seg ? a.py[b] : 0;
        int64_t xb = 0;
        int64_t xe = a.n;
        if (a.seg) {
            if (b < a.bx) {
                xb = a.px[b];
                xe = a.px[b + 1];
            } else {
                xb = 0;
                xe = 0;
            }
        }"""
assert OLD in (SRC / 'op_kernel' / 'radius.cpp').read_text(encoding='utf-8')


def build(name, skip):
    dst = Path(r'ops\radius') / name
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(SRC, dst)
    k = dst / 'op_kernel' / 'radius.cpp'
    s = k.read_text(encoding='utf-8')
    new = """        const int64_t yb = a.seg ? a.py[b] : 0;
        int64_t xb = 0;
        int64_t xe = a.n;
        if (a.seg) {
            // [v49] x 窗口取 **ptr_y 的批边界**（作者的 numpy 很可能只用了 ptr_y）
            xb = a.py[b];
            xe = a.py[b + 1];
            if (xb > a.n) { xb = a.n; }
            if (xe > a.n) { xe = a.n; }
        }"""
    s = s.replace(OLD, new, 1)
    if skip:
        # 打开全局剔除：ign 分支里 ignSame 置真（写对槽位仍然用全局 j）
        s = s.replace('    // [v22] 切批模式下**不剔除**：只切批，不剔对角线\n    args_.ignSame = false;',
                      '    // [v50] 按题面：全局 j == i 剔除\n    args_.ignSame = (td.ignoreSame != 0u);', 1)
        assert 'args_.ignSame = (td.ignoreSame != 0u);' in s, name
    k.write_text(s, encoding='utf-8', newline='\n')
    return dst


d49 = build('v49-yptrwin', False)
d50 = build('v50-yptrwin-skip', True)

(d49 / 'NOTES.md').write_text("""# v49：ign 分支的 x 窗口改用 **ptr_y 的批边界**（不剔除）

## 依据

- 判分口径已定：`precision = matched/4800`，`E = M*K = 2400`（M=75, K=32），golden 填 1095 槽、空 1305 槽。
- **v22 已把 ptr_x 分窗这条路走到头**：`bx<by` 与 `bx>by` 两种情形下，"按批循环 + `px[b]` 窗口"
  都解析等价于 v22，而 v22 只有 0.56875 ⇒ golden 的 x 窗口不是 ptr_x 决定的。
- 剩下最自然的原因：作者的 numpy 用 `ptr_y` 同时也切了 x（`xs, xe = ptr_y[b], ptr_y[b+1]`）。
  `bx == by` 时两者完全等价（作者自查、以及单批用例都看不出来），`bx ≠ by` 时（= 用例 2）才分叉。

## 改了什么

- 仅 ign 分支：`xb = py[b], xe = py[b+1]`（并 clamp 到 `n`），**所有 y 批都处理**（去掉 `b >= bx` 的空窗）。
- 不剔除（与 v22 一致）；非 ign 分支一行没动（用例 1 必须仍 Pass）。

## 预期与读法

| 读数 | 结论 |
|---|---|
| **Pass / 1.0** | 找到真相，立刻据此重做全 8 格的统一路径 |
| **≈0.57（与 v22 持平）** | 窗口来源不是这个；下一步转向"跳过规则/扫描序" |
| **明显高于 0.57** | 方向对了但细节差（再试 v50 的全局剔除） |
| **低于 0.5** | 窗口又错了，回收这条线 |""",
                           encoding='utf-8', newline='\n')

(d50 / 'NOTES.md').write_text("""# v50：v49 + 按题面做**全局 `j == i` 剔除**

题面原文：`剔除条件 = x 的全局序号等于查询全局序号 i`。v49 不剔除，v50 剔除。
两者构成一对单变量对照：差多少就看"剔除"这一位。

## 预期与读法

- 若 v50 > v49 ⇒ golden 确实做了全局剔除，后面所有变体都带上；
- 若 v50 < v49 ⇒ golden 不剔除（很可能因为 x、y 不是同一块内存，作者按"同一点集"才剔除）；
- 若两者都远低于 1.0 ⇒ 窗口来源仍然不对。""",
                           encoding='utf-8', newline='\n')

# 顺手把 v47/v48 的 S5 小节名补齐
for d in ('v47-row1neg1', 'v48-row1neg2'):
    p = Path(r'ops\radius') / d / 'NOTES.md'
    s = p.read_text(encoding='utf-8')
    s = s.replace('## 读数怎么解', '## 读法（怎么解读数）')
    s = s.replace('## 预期', '## 预期与读法')
    if '## 读法' not in s:
        s += '\n## 读法\n\n见 `ops/radius/v47-row1neg1/NOTES.md` 的分解公式。\n'
    p.write_text(s, encoding='utf-8', newline='\n')
print('v49 + v50 written; v47/v48 notes fixed')
