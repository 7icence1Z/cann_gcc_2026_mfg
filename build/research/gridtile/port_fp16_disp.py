"""把 v328 的分派三行（+其上方注释）逐字节搬进 v332：插在 fp32 分派收尾 `}` 之后、`#endif` 之前。"""
import hashlib
import sys

SRC = 'ops/radius/v328-vecgate-fp16/op_kernel/radius.cpp'
DST = 'ops/radius/v332-gridtile-fp32/op_kernel/radius.cpp'
C0 = '    // [v328] fp16 单批（!seg）⇒ 走 fp16 版向量门控扫描（与上面 fp32 那条**同一份门控**）：'
CALL = '        RadiusVecGateScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1);'
ENDIF = '#endif  // RADIUS_HAVE_VEC'
FP32CALL = '        RadiusVecGateScan<DD>(a, qs0, qs1, a0, b0, a1, b1);'


def md5(p):
    return hashlib.md5(open(p, 'rb').read()).hexdigest()


def main():
    src = open(SRC, encoding='utf-8', newline='').read().split('\n')
    dst = open(DST, encoding='utf-8', newline='').read().split('\n')

    i0 = src.index(C0)
    ic = src.index(CALL, i0)
    if src[ic + 1] != '        return;' or src[ic + 2] != '    }':
        sys.exit('ABORT: v328 fp16 分派尾部形状不符: %r %r' % (src[ic + 1], src[ic + 2]))
    block = src[i0:ic + 3]

    if any(C0 == s for s in dst):
        sys.exit('ABORT: v332 里已经有 fp16 分派了（重复插入）')
    j = dst.index(FP32CALL)
    if dst[j + 1] != '        return;' or dst[j + 2] != '    }':
        sys.exit('ABORT: v332 fp32 分派尾部形状不符')
    if dst[j + 3] != ENDIF:
        sys.exit('ABORT: v332 fp32 分派后不是 #endif: %r' % dst[j + 3])

    out = dst[:j + 3] + block + dst[j + 3:]
    open(DST, 'w', encoding='utf-8', newline='\n').write('\n'.join(out))
    print('inserted %d dispatch lines after v332 line %d' % (len(block), j + 3))
    print('dst md5 %s (%d B)' % (md5(DST), len(open(DST, 'rb').read())))


main()
