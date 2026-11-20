"""把 v328 的 fp16 向量臂（注释 + 函数体，逐字节）搬进 v332，插在 fp32 臂收尾 `}` 之后、
本包网格块的注释之前。纯文本搬移：不做任何重排/重写，保证 md5 级「原样」。"""
import hashlib
import sys

SRC = 'ops/radius/v328-vecgate-fp16/op_kernel/radius.cpp'
DST = 'ops/radius/v332-gridtile-fp32/op_kernel/radius.cpp'
ANCHOR_HEAD = '// ===== [v328] fp16 版向量门控扫描 ====='
ANCHOR_GRID = '// ============ [v332] 网格桶分块扫描（fp32 · !seg · 全长升序） ============'
ENDIF = '#endif  // RADIUS_HAVE_VEC'


def md5(p):
    return hashlib.md5(open(p, 'rb').read()).hexdigest()


def main():
    src = open(SRC, encoding='utf-8', newline='').read().split('\n')
    dst = open(DST, encoding='utf-8', newline='').read().split('\n')

    i0 = src.index(ANCHOR_HEAD)
    i1 = src.index(ENDIF, i0)
    # 函数体最后一个 `}` 之后到 #endif 之间必须只剩空行
    last = i1 - 1
    while src[last].strip() == '':
        last -= 1
    if src[last] != '}':
        sys.exit('ABORT: fp16 块尾部不是 "}"，实际 %r' % src[last])
    for k in range(last + 1, i1):
        if src[k].strip() != '':
            sys.exit('ABORT: fp16 块与 #endif 之间夹了非空行 %r' % src[k])
    block = src[i0:last + 1] + ['']          # 尾随一个空行，与源文件一致

    if any(ANCHOR_HEAD == s for s in dst):
        sys.exit('ABORT: v332 里已经有 fp16 块了（重复插入）')
    j = dst.index(ANCHOR_GRID)
    if dst[j - 1] != '}':
        sys.exit('ABORT: 网格块前一行不是 "}"，实际 %r' % dst[j - 1])

    out = dst[:j] + block + dst[j:]
    open(DST, 'w', encoding='utf-8', newline='\n').write('\n'.join(out))
    print('inserted %d lines at v332 line %d' % (len(block), j + 1))
    print('src md5 %s (%d B)' % (md5(SRC), len(open(SRC, 'rb').read())))
    print('dst md5 %s (%d B)' % (md5(DST), len(open(DST, 'rb').read())))


main()
