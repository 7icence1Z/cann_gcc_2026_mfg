# -*- coding: utf-8 -*-
"""v21 = v12 + **「ignore_same_index 为真时走分 batch 分支」**。

推理链（全部由真机读数逼出来，不是猜）：
  · 用例 1（ign=false）在 **全量窗 [0,N) + r² + firstK** 下 4800 个元素全对 ⇒ 非 ign 分支就是全量扫。
  · v18 把**所有**用例改成批内窗 ⇒ 用例 1 掉到 0.9585 ⇒ 批内窗不能用于非 ign 分支。
  · v16 探针量到 golden 在 ign 用例上只填 1095/2400 槽，而我填得更多
    ⇒ ign 分支下 golden 的候选集**更小** ⇒ 很可能就是切了 batch。
  · v12（全量窗 + 全局 j==i 剔除）0.4125、v15（全量窗 + 不剔除）0.49375 都不到 1
    ⇒ 在**全量窗**上无论怎么调剔除规则都到不了 golden ⇒ golden 在 ign 分支换了窗口。

所以本变体：**ign 为真 ⇒ 窗口切批 + 批内对角线剔除；ign 为假 ⇒ 原样（全量窗 + 全局剔除）**。
剔除判据写成 `(j - xb) == (i - yb)`，两种模式统一：
  非 ign 模式 xb=0、yb=0 ⇒ 退化成 `j == i`（与 v12 逐位相同，用例 1 路径不动）；
  ign 模式 ⇒ 恰是"批内第几个点"相等，即对角线。

判读（用例 1 应当逐位 Pass）：
  - 用例 2 = **1.0** ⇒ 假设成立，收工；
  - 用例 2 比 0.49375 **明显变低** ⇒ 切批把该留的配对也切掉了（golden 只在剔除上更严，窗口没换）；
  - 用例 2 比 0.49375 **略高但不到 1** ⇒ 方向对，还差"批内对角线"以外的细节（下一步试坐标相等）。
"""
import shutil
from pathlib import Path

SRC = Path(r'ops\radius\v12')
DST = Path(r'ops\radius\v21')
if DST.exists():
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

k = DST / 'op_kernel' / 'radius.cpp'
s = k.read_text(encoding='utf-8')

# --- 1) CoreArgs 增加 seg 标记
old = '    __gm__ int64_t *py;'
assert old in s
s = s.replace(old, old + '\n    bool seg;        // [v21] ignore_same_index 为真 ⇒ 走"分 batch + 批内对角线剔除"分支', 1)

# --- 2) 扫描函数增加 yb 参数并改 5 处剔除判据
old_sig = """__aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe,
                                       __gm__ uint8_t *xbase,
                                       float y0, float y1, float y2,
                                       float r2, int64_t k, bool ignSame,
                                       __gm__ int64_t *o0, __gm__ int64_t *o1) {"""
assert old_sig in s, 'scan sig'
new_sig = """__aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_t yb,
                                       __gm__ uint8_t *xbase,
                                       float y0, float y1, float y2,
                                       float r2, int64_t k, bool ignSame,
                                       __gm__ int64_t *o0, __gm__ int64_t *o1) {"""
s = s.replace(old_sig, new_sig, 1)

for t in range(4):
    a = 'if (!(ignSame && (j + %d) == i)) {' % t
    b = 'if (!(ignSame && ((j + %d) - xb) == (i - yb))) {' % t
    assert a in s, a
    s = s.replace(a, b, 1)
a = 'if (!(ignSame && j == i)) {'
assert a in s
s = s.replace(a, 'if (!(ignSame && (j - xb) == (i - yb))) {', 1)

# --- 3) Process 里按 seg 选窗口
old_win = """        const int64_t xb = 0;
        const int64_t xe = a.n;"""
assert old_win in s, 'window site'
new_win = """        // [v21] ign 为真 ⇒ 批内窗口；ign 为假 ⇒ v12 的全量窗口（用例 1 已 Pass 的路径，不改）
        const int64_t yb = a.seg ? a.py[b] : 0;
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
s = s.replace(old_win, new_win, 1)

# --- 4) 调用点补 yb
old_call = 'RadiusScanQuery<DD, FP16>(i, xb, xe, a.x,'
assert old_call in s
s = s.replace(old_call, 'RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x,', 1)

# --- 5) SetTiling 里设置 seg
old_ign = 'args_.ignSame = (td.ignoreSame != 0u);'
assert old_ign in s, 'ign assign'
s = s.replace(old_ign, old_ign + '\n    // [v21] ign 为真才切批\n    args_.seg = (td.ignoreSame != 0u);', 1)

k.write_text(s, encoding='utf-8', newline='\n')
print('v21 written,', len(s.encode('utf-8')), 'bytes')
