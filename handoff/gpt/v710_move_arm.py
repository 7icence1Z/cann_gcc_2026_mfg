# -*- coding: utf-8 -*-
"""把 v710 的 Cube 臂整块从 [CORE-END] 前**搬**到 RadiusRunRange 之前。

原因（第一次跑自造用例暴露）：调用点在 `RadiusRunRange` 里（内核 ~L1950），
而臂体与 `#define RADIUS_CUBE_ARM 1` 原来放在文件末尾（~L2080）⇒ 调用点的
`#if defined(RADIUS_CUBE_ARM)` 在预处理期就为假，整条调用被**静默编掉**，
自造用例 8/8 "A==B 但没进臂" —— 这正是 AGENTS §8-5 说的"那条分支到底跑没跑"。
"""
import io

P = r'D:\cann_gcc_2026_mfg\ops\radius\v710-cubedist\op_kernel\radius.cpp'
with io.open(P, encoding='utf-8', newline='') as f:
    src = f.read()
assert '\r\n' not in src

START = '// =====================================================================================\n// [v710-cubedist] '
END = '\n// ======== [CORE-END] ========'
ANCHOR = 'template <int DD, bool FP16>\n__aicore__ inline void RadiusRunRange('

i = src.find(START)
assert i > 0, 'start not found'
j = src.find(END, i)
assert j > i, 'end not found'
block = src[i:j]
assert 'RadiusCubeArm' in block and 'RADIUS_CUBE_ARM 1' in block

src2 = src[:i] + src[j:]                      # 摘掉尾部整块（保留 CORE-END 前的换行结构）
k = src2.find(ANCHOR)
assert k > 0, 'anchor not found'
assert '#define RADIUS_CUBE_ARM 1' not in src2, '摘除不干净（define 还在）'
assert src2.count('RadiusCubeArm') == 1, '摘除不干净：调用点应只剩 1 处'
src2 = src2[:k] + block + '\n' + src2[k:]     # 插到 RadiusRunRange 之前

with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
    f.write(src2)
print('OK  block=%d B  ->  before RadiusRunRange at char %d' % (len(block), k))
print('call-site line:', src2[:src2.find('if (RadiusCubeArm<DD>')].count('\n') + 1)
print('define  line  :', src2[:src2.find('#define RADIUS_CUBE_ARM 1')].count('\n') + 1)
print('body    line  :', src2[:src2.find('__aicore__ inline bool RadiusCubeArm')].count('\n') + 1)
print('crlf          :', src2.count('\r\n'))
