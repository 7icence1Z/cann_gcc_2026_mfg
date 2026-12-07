# -*- coding: utf-8 -*-
"""v2188-c3-bulkarm 的**建包器**（只从 v2136 整目录复制，再改 op_kernel/radius.cpp 的 1 行）。

唯一变量（`ops/radius/v2136-c2-thin-unlock/op_kernel/radius.cpp` L4703，raw-LF 口径 = `split('\\n')` 下标 4702）：

    删：            if (qsArm) { spOK = false; }        // 二选一：…
    加：            // [v2188] 保留 spOK：…（2 行注释）

其余三个上传文件**逐字节复制**（不经过任何文本重编码 ⇒ 不存在 CRLF 风险）。

用法：python -X utf8 -B build/v2188_make.py
"""
import hashlib
import io
import os
import shutil
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
BASE = os.path.join(ROOT, 'ops', 'radius', 'v2136-c2-thin-unlock')
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2188-c3-bulkarm')

UPL = ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
       'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']
KERN = 'op_kernel/radius.cpp'

OLD = '            if (qsArm) { spOK = false; }'
NEW = ('            // [v2188] 保留 spOK：c3 (al64>=512, qn<8) 实测 qsArmOK=0 导致 62% 查询退回 O(nhx*kk) 标量插入排序；\n'
       '            //         改为优先走整池排序 + 逐查询 bulk 压实，qsArm 仅在 spOK==false 时兜底。')


def md5b(b):
    return hashlib.md5(b).hexdigest()


def main():
    if os.path.exists(PKG):
        raise SystemExit('目标已存在（拒绝覆盖，防止把并发改动冲掉）：' + PKG)
    os.makedirs(os.path.join(PKG, 'op_kernel'), exist_ok=True)
    os.makedirs(os.path.join(PKG, 'op_host'), exist_ok=True)

    # 三个不动的文件：二进制逐字节复制
    for rel in UPL:
        if rel == KERN:
            continue
        src = os.path.join(BASE, rel)
        dst = os.path.join(PKG, rel)
        shutil.copyfile(src, dst)
        a = io.open(src, 'rb').read()
        b = io.open(dst, 'rb').read()
        assert a == b, '复制不逐字节相同: ' + rel
        print('  copy  %-32s %7d B  md5 %s' % (rel, len(b), md5b(b)))

    # 唯一变量：逐行替换（行号 + 前缀双保险）
    src = os.path.join(BASE, KERN)
    raw = io.open(src, 'rb').read()
    assert b'\r' not in raw, '父包 kernel 含 CR（不应该）'
    t = raw.decode('utf-8')
    lines = t.split('\n')
    assert len(lines) == 5755, '父包行数变了: %d' % len(lines)
    hit = [i for i, l in enumerate(lines) if l.startswith(OLD)]
    assert hit == [4702], '唯一变量行定位失败（期望 4702）：%r' % hit
    assert lines[4702].startswith('            if (qsArm) { spOK = false; }'), lines[4702]
    lines[4702] = NEW
    out = '\n'.join(lines)
    dst = os.path.join(PKG, KERN)
    with io.open(dst, 'w', encoding='utf-8', newline='\n') as f:
        f.write(out)
    b = io.open(dst, 'rb').read()
    assert b'\r' not in b, '产物含 CR'
    print('  edit  %-32s %7d B  md5 %s' % (KERN, len(b), md5b(b)))
    print('  Δ字节 = %+d' % (len(b) - len(raw)))
    print('RESULT: MADE %s' % PKG)
    return 0


if __name__ == '__main__':
    sys.exit(main())
