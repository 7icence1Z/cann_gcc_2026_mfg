# -*- coding: utf-8 -*-
"""v2149-us4-break：建包（4 文件整目录抄自父包 v2136-c2-thin-unlock，逐字节），
再把 **v2143-us4-lowb 的 segA 补丁**（9 处 hunk，全部落在 `segA` 支内）逐字重放上去。

为什么重放而不是直接抄 v2143 的 kernel：本包的血统必须是父包 `v2136`（用户红线），
而 v2143 的 segA 向量化发布是**已被本机 460 用例 × 8 个 bn 三列差分判 PASS** 的现成改动
（`build/v2143_verify.py`），重做一遍等于白烧额度。重放后立刻断言
`md5(本包 kernel) == md5(v2143 kernel)` ⇒ "起点确实是父包 + 那一处补丁"，一个字节都不含糊。

用法：python -X utf8 -B build/v2149_prep.py
"""
import difflib
import hashlib
import io
import os
import shutil
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
OPS = os.path.join(ROOT, 'ops', 'radius')

PARENT = 'v2136-c2-thin-unlock'
SEGA = 'v2143-us4-lowb'
PKG = 'v2149-us4-break'

FILES = [
    ('op_kernel/radius.cpp', 'op_kernel/radius.cpp'),
    ('op_host/radius.cpp', 'op_host/radius.cpp'),
    ('op_kernel/radius_tiling.h', 'op_kernel/radius_tiling.h'),
    ('op_kernel/tiling_key_radius.h', 'op_kernel/tiling_key_radius.h'),
]

# 父包 4 文件与 v2143 的 md5（父包 = v2136 已发那发；v2143 = 未发）
MD5_PARENT = {
    'op_kernel/radius.cpp': 'f1c4236dce5f6642a1446dedff3938a3',
    'op_host/radius.cpp': None,
}
MD5_SEGA_KERNEL = 'c03d37d5586de3aaa3611c3943240921'


def md5(b):
    return hashlib.md5(b).hexdigest()


def main():
    dst_root = os.path.join(OPS, PKG)
    if os.path.isdir(dst_root):
        raise SystemExit('已存在，拒绝覆盖: %s' % dst_root)
    for src_rel, dst_rel in FILES:
        s = os.path.join(OPS, PARENT, src_rel)
        d = os.path.join(dst_root, dst_rel)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        sb = io.open(s, 'rb').read()
        assert b'\r\n' not in sb, 'CRLF: %s' % s
        io.open(d, 'wb').write(sb)
        print('  抄 %-28s %7d B  md5 %s' % (src_rel, len(sb), md5(sb)))

    #   ===== 重放 v2143 的 segA 补丁 =====
    a_p = os.path.join(OPS, PARENT, 'op_kernel/radius.cpp')
    b_p = os.path.join(OPS, SEGA, 'op_kernel/radius.cpp')
    ta = io.open(a_p, 'rb').read().decode('utf-8')
    tb = io.open(b_p, 'rb').read().decode('utf-8')
    assert md5(ta.encode('utf-8')) == MD5_PARENT['op_kernel/radius.cpp']
    assert md5(tb.encode('utf-8')) == MD5_SEGA_KERNEL

    la, lb = ta.split('\n'), tb.split('\n')
    sm = difflib.SequenceMatcher(None, la, lb, autojunk=False)
    hunks = [o for o in sm.get_opcodes() if o[0] != 'equal']
    print('  segA 补丁 hunk 数 = %d' % len(hunks))

    #   只允许落在 segA 支内（a 行号区间 [2569, 2790)），并且不许碰下面三块
    #   （距离链 2606-2621 / 预填+GatherMask+发布 2650-2677 / 造表 2458-2487）
    forbidden = [(2383, 2560), (2600, 2690), (2830, 2900)]
    out = la[:]
    for tag, i1, i2, j1, j2 in sorted(hunks, key=lambda o: -o[1]):
        assert 2565 <= i1 and i2 <= 2790, 'hunk 越界 a[%d,%d)' % (i1, i2)
        for f1, f2 in forbidden:
            assert not (i1 < f2 and f1 < i2), 'hunk 踩冻结区 a[%d,%d) vs [%d,%d)' % (i1, i2, f1, f2)
        out[i1:i2] = lb[j1:j2]
    patched = '\n'.join(out).encode('utf-8')
    assert md5(patched) == MD5_SEGA_KERNEL, 'md5 不符: %s' % md5(patched)
    dp = os.path.join(dst_root, 'op_kernel/radius.cpp')
    io.open(dp, 'wb').write(patched)
    print('  segA 补丁后 kernel md5 = %s（== v2143，逐字节）' % md5(patched))
    print('  行数 %d / %d B / CRLF %d' % (patched.count(b'\n'), len(patched), patched.count(b'\r\n')))
    print('RESULT: PREP OK  ->  %s' % dst_root)


if __name__ == '__main__':
    main()
