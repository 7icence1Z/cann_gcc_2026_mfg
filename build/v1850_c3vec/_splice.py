# -*- coding: utf-8 -*-
"""把 build/v1850_c3vec/_c3vec_block.cpp 拼进 ops/radius/v1850-c3vec/op_kernel/radius.cpp。

锚点唯一性在脚本里硬校验（各出现 1 次）；只在父包 md5 未漂移 + 尚未拼过时才写。
写出用 newline='\\n'（Windows 上不显式指定会产出 CRLF ⇒ pre_submit A6 整包拦下）。
"""
import hashlib
import io
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
KER = os.path.join(ROOT, 'ops', 'radius', 'v1850-c3vec', 'op_kernel', 'radius.cpp')
BLK = os.path.join(ROOT, 'build', 'v1850_c3vec', '_c3vec_block.cpp')
PARENT_MD5 = '849C2E251F4BF0B7F8F81B89C2A31285'   # ops/radius/v1791-small-direct-gm/op_kernel/radius.cpp

ANCHOR_TAIL = ('    SetFlag<HardEvent::MTE3_V>(0);\n'
               '    WaitFlag<HardEvent::MTE3_V>(0);\n'
               '    return true;\n'
               '}\n'
               '#endif  // RADIUS_HAVE_VEC\n')

ANCHOR_CALL = ('    if constexpr (SMALL_US) {\n'
               '        if (RadiusSmallDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n'
               '    }\n')

CALL_NEW = ('    // [v1850 · 本包唯一新增] c3 专用「命中槽位直落 + 批量 y 前导」臂（实现见上方的\n'
            '    //   `RadiusC3Direct`，设计/依据/预登记判据见 NOTES.md）。\n'
            '    //   编译期只实例化 <2,true> 一支（`DD`/`FP16` 是模板参）⇒ c1/c2/c4/c5/c6/c7/c8 的\n'
            '    //   二进制**零增长**；运行期闸全 fail-closed，不过就一个字节都不写、原路照走。\n'
            '    if constexpr (!SMALL_US && FP16 && DD == 2) {\n'
            '        if (RadiusC3Direct<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n'
            '    }\n')


def md5(b):
    return hashlib.md5(b).hexdigest().upper()


def main():
    raw = open(KER, 'rb').read()
    cur = md5(raw)
    text = io.open(KER, encoding='utf-8', newline='').read()

    if 'RadiusC3Direct' in text:
        raise SystemExit('已拼过（含 RadiusC3Direct），拒绝重复拼接：%s' % KER)
    if cur != PARENT_MD5:
        raise SystemExit('父包 md5 漂移：期望 %s，实得 %s' % (PARENT_MD5, cur))
    if text.count(ANCHOR_TAIL) != 1:
        raise SystemExit('尾锚点出现 %d 次（应为 1）' % text.count(ANCHOR_TAIL))
    if text.count(ANCHOR_CALL) != 1:
        raise SystemExit('调用锚点出现 %d 次（应为 1）' % text.count(ANCHOR_CALL))

    blk = io.open(BLK, encoding='utf-8', newline='').read()
    if '\r' in blk:
        raise SystemExit('_c3vec_block.cpp 里有 CR，先修文件')
    if not blk.startswith('\n') or not blk.endswith('\n'):
        raise SystemExit('_c3vec_block.cpp 必须首尾各有一个换行')

    out = text.replace(ANCHOR_TAIL, ANCHOR_TAIL[:-len('#endif  // RADIUS_HAVE_VEC\n')]
                       + blk + '#endif  // RADIUS_HAVE_VEC\n', 1)
    assert out.count(ANCHOR_CALL) == 1
    out = out.replace(ANCHOR_CALL, ANCHOR_CALL + CALL_NEW, 1)
    if '\r' in out:
        raise SystemExit('结果里有 CR（锚点或 BLK 混入了 CRLF）')

    with io.open(KER, 'w', encoding='utf-8', newline='\n') as f:
        f.write(out)

    raw2 = open(KER, 'rb').read()
    print('父包 md5      : %s' % PARENT_MD5)
    print('拼接后 md5    : %s' % md5(raw2))
    print('字节          : %d -> %d (+%d)' % (len(raw), len(raw2), len(raw2) - len(raw)))
    print('CRLF          : %d' % raw2.count(b'\r\n'))
    print('CR 总数       : %d' % raw2.count(b'\r'))
    print('行数          : %d' % raw2.count(b'\n'))
    print('RadiusC3Direct 出现: %d' % raw2.count(b'RadiusC3Direct'))
    print('源大小 <390KB : %s (%d B)' % (len(raw2) < 390 * 1024, len(raw2)))
    return 0


sys.exit(main())
