import io
K = io.open('ops/radius/v2221-s4pack-c4dma/op_kernel/radius.cpp','r',encoding='utf-8',newline='').read().split('\n')
print('--- L2346-2432 非注释行 ---')
for i in range(2346,2433):
    s=K[i-1].strip()
    if s and not s.startswith('//'): print('%5d %s' % (i, s[:150]))
print()
print('--- L2289-2660 里的 PIPE_ALL / DataCopy / Gather / Cast / SetValue 行号 ---')
import re
for i in range(2289,2661):
    s=K[i-1]
    for k in ('PipeBarrier<PIPE_ALL>','DataCopyPad(','DataCopy(','SetFlag<','WaitFlag<','GatherMask(','Gather(','Cast(','Duplicate('):
        if k in s and not s.strip().startswith('//'):
            print('%5d %-14s %s' % (i, k, s.strip()[:110])); break
