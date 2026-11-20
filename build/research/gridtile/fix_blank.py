"""把 fp16 块前的那个空行补回来（v328 在 fp32 臂收尾 `}` 与 fp16 注释之间有一行空行），
使 v328 → v332 的差异变成**纯新增、删除 0 行**。"""
import hashlib
import sys

DST = 'ops/radius/v332-gridtile-fp32/op_kernel/radius.cpp'
HEAD = '// ===== [v328] fp16 版向量门控扫描 ====='

L = open(DST, encoding='utf-8', newline='').read().split('\n')
j = L.index(HEAD)
if L[j - 1].strip() != '':
    if L[j - 1] != '}':
        sys.exit('ABORT: fp16 注释前一行不是 "}" 也不是空行: %r' % L[j - 1])
    L = L[:j] + [''] + L[j:]
    open(DST, 'w', encoding='utf-8', newline='\n').write('\n'.join(L))
    print('inserted one blank line before fp16 comment (now line %d)' % (j + 1))
else:
    print('already has blank line before fp16 comment, no change')
print('dst md5 %s (%d B)' % (hashlib.md5(open(DST, 'rb').read()).hexdigest(), len(open(DST, 'rb').read())))
