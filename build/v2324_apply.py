# -*- coding: utf-8 -*-
"""v2324-csr-qbatch：v2323-v2202-best + **删掉批内逐迭代 V 屏障**（唯一变量）。

背景（先纠正前提）：v2323 的距离主链**已经是多查询打包**（v2041/v2091 QBT）：
    for ts: Adds(tgt[ts*as], src, -y, al)      // nb 条背靠背，无屏障
    PipeBarrier<PIPE_V>()
    Mul(tgt, tgt, tgt, w)                      // 1 条长 op，w = nb*as
    PipeBarrier<PIPE_V>()
    (d==1) Add(dB, dB, tgt, w); PipeBarrier   // 整个批 5 道屏障
⇒ "8 条 op × 每条查询" 的串行链在 v2323 里**不存在**，重做是零改动。

本包打的是**剩下的真气泡**：`spOK` 批内两个 `for (tq < nb)` 小循环各带一条
`if (tq + 1 < nb) { PipeBarrier<PIPE_V>(); }` ⇒ 每批白付 2*(nb-1) 次流水排空
（nb=8..16、每次 op 仅 64~256 lane / 1~4 repeat，正是最不划算的形态）。

安全性论证（地址集合互斥 ⇒ 无需逐迭代屏障）：
  * GatherMask 循环：第 tq 次只写 `ddI[tq*as, tq*as+al)`（写 ≤ al ≤ as），
    读 `u.ppj`（只读）与 `msk[tq*as/32]`（只读）⇒ **写集两两不交**；
    循环后紧跟 `PipeBarrier<PIPE_ALL>()` ⇒ V→S 一次，`nhv[]` 可见性不变。
  * Cast 循环：第 tq 次读 `dd[tq*as, tq*as+nc8)`、写 `row32[tq*kk8, ...+nc8)`，
    `nc8 <= al <= as`、`kk8 <= as`（`rowBo = (pcap/2)/kk8` 保证 nb*kk8 <= pcap/2 <= row32 容量）
    ⇒ 读写集两两不交；**删除 nb-1 道，循环后补 1 道**（下一批 `Duplicate(row32, -1)` 要读它）。
净效果：每批屏障数 `2*nb` → 2，c4（T=8）省 14 道/批，c6（T=16）省 30 道/批。
"""
import io
import os
import shutil

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2323-v2202-best')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2324-csr-qbatch')
NT = os.path.join(ROOT, 'build', 'v2324_NOTES.md')

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

K = os.path.join(DST, 'op_kernel', 'radius.cpp')
s = io.open(K, encoding='utf-8', newline='').read()

# ---- ① GatherMask 批内循环：删逐迭代屏障（循环后有 PIPE_ALL）----
a1 = ('                            if (tq + 1 < nb) { PipeBarrier<PIPE_V>(); }\n'
      '                        }\n'
      '                        PipeBarrier<PIPE_ALL>();          // 整个批 **一次** V→S：`nhv[]` 全部可见\n')
assert s.count(a1) == 1, 'a1 %d' % s.count(a1)
b1 = ('                            // [v2324] 节奏：本循环每次只写 `ddI[tq*as, +al)`、只读 ppj/msk\n'
      '                            //   ⇒ 写集两两不交，**逐迭代屏障纯属白付排空**；循环后的 PIPE_ALL 已覆盖可见性。\n'
      '                        }\n'
      '                        PipeBarrier<PIPE_ALL>();          // 整个批 **一次** V→S：`nhv[]` 全部可见\n')
s = s.replace(a1, b1)

# ---- ② Cast 批内循环：删逐迭代屏障，循环后补 1 道 ----
a2 = ('                            pCN[(uint32_t)qi] = (float)(int32_t)cnt;\n'
      '                            if (tq + 1 < nb) { PipeBarrier<PIPE_V>(); }\n'
      '                        }\n')
assert s.count(a2) == 1, 'a2 %d' % s.count(a2)
b2 = ('                            pCN[(uint32_t)qi] = (float)(int32_t)cnt;\n'
      '                        }\n'
      '                        // [v2324] 每次 Cast 读 `dd[tq*as, +nc8)`、写 `row32[tq*kk8, +nc8)`，\n'
      '                        //   两两不交 ⇒ nb-1 道屏障删掉，整批只留**最后这 1 道**（下一批 Duplicate 要读 row32）。\n'
      '                        PipeBarrier<PIPE_V>();\n')
s = s.replace(a2, b2)

with io.open(K, 'w', encoding='utf-8', newline='\n') as f:
    f.write(s)

if os.path.exists(NT):
    shutil.copyfile(NT, os.path.join(DST, 'NOTES.md'))

print('pkg   :', DST)
print('kernel: %d B crlf=%d bom=%s' % (len(s.encode('utf-8')), s.count('\r\n'), s.startswith('\ufeff')))
print('逐迭代屏障残留:', s.count('if (tq + 1 < nb) { PipeBarrier<PIPE_V>(); }'))
tot = 0
for fn in ['op_kernel/radius.cpp', 'op_host/radius.cpp', 'op_kernel/radius_tiling.h',
           'op_kernel/tiling_key_radius.h']:
    b = io.open(os.path.join(DST, fn), encoding='utf-8', newline='').read()
    n = len(b.encode('utf-8'))
    tot += n
    print('%-32s %7d B crlf=%d bom=%s' % (fn, n, b.count('\r\n'), b.startswith('\ufeff')))
print('workspace=0 :', 'currentWorkspace[0] = 0;' in
      io.open(os.path.join(DST, 'op_host', 'radius.cpp'), encoding='utf-8', newline='').read())
print('4 上传文件 = %d   cap 386000 -> headroom %d' % (tot, 386000 - tot))
