# -*- coding: utf-8 -*-
"""v2233-s5evt 生成脚本：把 v2221-s4pack-c4dma 的阶段 5 热路径上 4 处
`PipeBarrier<PIPE_ALL>()` 换成**代码自身注释指明的那一条精准事件**（不改任何 DMA / 访存 / 数据流）。

唯一变量：同步原语从"全流水线排空"降为"单条依赖边"。事件方向逐条由原文注释确定：
  L4980 `// V 投毒 → MTE2 覆写同一段 UB`        ⇒ V→MTE2
  L5080 `// 全部 MTE2 落地 → V 可以读池`        ⇒ MTE2→V
  L5207 `// 整个批 一次 V→S：nhv[] 全部可见`     ⇒ V→S
  L5326 `// S 写 rw / V 写 row32 -> 读`          ⇒ S→V
L5091 / L5350 两处**原文无注释、依赖边不明**，保持 `PIPE_ALL` 不动（不猜）。
"""
import io
import os
import shutil

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2221-s4pack-c4dma')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2233-s5evt')

PATCH = {
    4980: ('            PipeBarrier<PIPE_ALL>();          // V 投毒 → MTE2 覆写同一段 UB',
           '            // [v2233] 原 `PipeBarrier<PIPE_ALL>()`：满流水线排空。依赖只有一条边（V 写完池 → MTE2 覆写）\n'
           '            SetFlag<HardEvent::V_MTE2>(0);\n'
           '            WaitFlag<HardEvent::V_MTE2>(0);'),
    5080: ('            PipeBarrier<PIPE_ALL>();          // 全部 MTE2 落地 → V 可以读池',
           '            // [v2233] 原 `PipeBarrier<PIPE_ALL>()`：依赖只有一条边（池 DMA 落地 → V/排序读池）\n'
           '            SetFlag<HardEvent::MTE2_V>(0);\n'
           '            WaitFlag<HardEvent::MTE2_V>(0);'),
    5207: ('                        PipeBarrier<PIPE_ALL>();          // 整个批 **一次** V→S：`nhv[]` 全部可见',
           '                        // [v2233] 原 `PipeBarrier<PIPE_ALL>()`：`nhv[]` 由 `GatherMask`（V）写、随后逐查询标量读 ⇒ 只有 V→S 一条边\n'
           '                        SetFlag<HardEvent::V_S>(0);\n'
           '                        WaitFlag<HardEvent::V_S>(0);'),
    5326: ('                    PipeBarrier<PIPE_ALL>();          // S 写 `rw` / V 写 `row32` -> 读',
           '                    // [v2233] 原 `PipeBarrier<PIPE_ALL>()`：`rw` 是标量 `SetValue` 写的、消费者是 `Cast`（V）⇒ 只有 S→V\n'
           '                    //   紧跟的 `PipeBarrier<PIPE_V>()` 仍按纪律 0 保留，V(写) → MTE3(搬出) 的边由既有事件承担\n'
           '                    SetFlag<HardEvent::S_V>(0);\n'
           '                    WaitFlag<HardEvent::S_V>(0);'),
}


def main():
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    t = io.open(kp, encoding='utf-8', newline='').read()
    L = t.split('\n')
    for n, (old, new) in sorted(PATCH.items()):
        assert L[n - 1] == old, 'L%d 原文不符: %r' % (n, L[n - 1])
        L[n - 1] = new
    # 逐行号倒序已无用（整体替换，行长变化不影响行号）
    io.open(kp, 'w', encoding='utf-8', newline='\n').write('\n'.join(L))
    # 体检
    t2 = io.open(kp, encoding='utf-8', newline='').read()
    print('PIPE_ALL 计数: %d（父包 %d）' % (t2.count('PipeBarrier<PIPE_ALL>()'), t.count('PipeBarrier<PIPE_ALL>()')))
    for ev in ('V_MTE2', 'MTE2_V', 'V_S', 'S_V'):
        print('  SetFlag<%s> 计数 %d' % (ev, t2.count('SetFlag<HardEvent::%s>' % ev)))
    print('CRLF =', t2.count('\r\n'))
    print('PRINTF/getenv/cstdio/iostream =', sum(t2.count(w) for w in ('PRINTF', 'getenv', 'cstdio', 'iostream')))
    print('noinline =', t2.count('__attribute__((noinline))'))
    for f in sorted(os.listdir(DST)):
        p = os.path.join(DST, f)
        if os.path.isfile(p):
            print('  %-24s %7d' % (f, os.path.getsize(p)))
        else:
            for g in sorted(os.listdir(p)):
                print('  %-24s %7d' % (f + '/' + g, os.path.getsize(os.path.join(p, g))))
    tot = 0
    for dp, _, fs in os.walk(DST):
        for g in fs:
            tot += os.path.getsize(os.path.join(dp, g))
    print('4 文件合计 =', tot)


if __name__ == '__main__':
    main()
