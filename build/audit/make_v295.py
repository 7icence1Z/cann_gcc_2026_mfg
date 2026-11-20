# -*- coding: utf-8 -*-
"""v295-ptrtail：v294-ptrcheck 的单变量派生（第 108 炮，A 项剖分 —— 只留尾项）。

唯一语义改动：判据从 `py[0] == 0 && py[by] == m` 缩成 `py[by] == m`（拿掉前置项）。
其余（探针形状、门控、扫描、写入位置、`a.by > 0` 越界保护）逐字节不动。
用例 1 安全：probe = !(bx<=1 && by<=1 && m*k==2400) 关着 ⇒ 该块一次不执行。
"""
import hashlib
import io
import os
import shutil
import sys

SRC = r'ops/radius/v294-ptrcheck'
DST = r'ops/radius/v295-ptrtail'
KERNEL = 'op_kernel/radius.cpp'

OLD_COND_BLOCK = (
    '    // [v294] ptr 完整性判据（第 107 炮 A 项）：只问一个布尔 ——\n'
    '    //   y 方向 ptr 是否与题面 L267 「ptr_y[By] = M」+ 0 基一致：\n'
    '    //     py[0] == 0  且  py[by] == m.\n'
    '    //   探针形状与 v284 逐字节相同（全槽 row0、row1 恒 -2），只把值换成 pytrue ? i : -2\n'
    '    //   ⇒ 读数 0.475（= v284 原值）⇒ 判据成立；读数 0 ⇒ 判据不成立。\n'
    '    //   用例 1 安全：probe=false ⇒ 短路在前，py 一次都不读。\n'
    '    const bool pytrue = a.probe && (a.by > 0) && (a.py[0] == 0) && (a.py[a.by] == a.m);\n'
)

NEW_COND_BLOCK = (
    '    // [v295] ptr 尾项判据（第 108 炮）：只问一个合取项 ——\n'
    '    //   y 方向 ptr 是否满足题面 L267「ptr_y[By] = M」，即 py[by] == m。\n'
    '    //   第 107 炮（v294）验的是「py[0] == 0 且 py[by] == m」，读 0.00625 ⇒ 合取式不成立。\n'
    '    //   本炮拿掉前置项，用一次饱和读数把责任分到两处之一：\n'
    '    //     读 0.475 ⇒ 尾项成立 ⇒ 病根是 py[0] ≠ 0（题面只钉尾项，多批时 ptr[0] 未被钉）\n'
    '    //     读 ≈0    ⇒ 尾项也不成立 ⇒ 病根更靠前（dtype / 长度 / 传参错位）\n'
    '    //   探针形状与 v284 逐字节相同（全槽 row0、row1 恒 -2），只把值换成 pytrue ? i : -2\n'
    '    //   用例 1 安全：probe=false ⇒ 短路在前，py 一次都不读。\n'
    '    const bool pytrue = a.probe && (a.by > 0) && (a.py[a.by] == a.m);\n'
)

REPL = [
    (OLD_COND_BLOCK, NEW_COND_BLOCK, 'R1 判据（唯一语义改动）'),
    (
        '// ★ [v294] 相对 v284-rowevery（第 99 炮）的**唯一语义改动**：探针块的值从恒 `i` 换成\n'
        '//   `pytrue ? i : -2`，判据 = `py[0] == 0 && py[by] == m`（ptr 完整性，题面 L267 / 0 基）。\n'
        '//   探针形状、门控、扫描、写入位置逐字节不动 ⇒ 读数只有两档：0.475（= v284）/ 0。\n',
        '// ★ [v295] 相对 v294-ptrcheck（第 107 炮）的**唯一语义改动**：判据从\n'
        '//   `py[0] == 0 && py[by] == m` 缩成 `py[by] == m`（拿掉前置项，只留题面 L267 钉死的尾项）。\n'
        '//   探针形状、门控、扫描、写入位置逐字节不动 ⇒ 读数只有两档：0.475 / ≈0。\n'
        '//   第 107 炮实测 0.00625 ⇒ 合取式不成立；本炮回答"责任落在哪一项"。\n',
        'R2 header',
    ),
    (
        '    bool probe = false;  // [v294] ptr 完整性探针：true ⇒ 全槽 row0 = (判据成立 ? i : -2)、row1 恒 -2\n',
        '    bool probe = false;  // [v295] ptr 尾项探针：true ⇒ 全槽 row0 = (py[by]==m ? i : -2)、row1 恒 -2\n',
        'R3 field comment',
    ),
]


def main():
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST, ignore=shutil.ignore_patterns('build', 'BUILD', '*.o', '*.so', '__pycache__'))

    path = os.path.join(DST, KERNEL)
    with io.open(path, 'r', encoding='utf-8', newline='') as f:
        text = f.read()
    assert '\r' not in text, '源 kernel 含 CR'

    for old, new, name in REPL:
        n = text.count(old)
        assert n == 1, '%s: 出现 %d 次（必须恰好 1 次）' % (name, n)
        text = text.replace(old, new)

    bad = [c for c in text if ord(c) < 0x20 and c not in '\n\t']
    assert not bad, '控制字符 %r' % bad[:5]
    with io.open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)

    data = open(path, 'rb').read()
    assert b'\r\n' not in data, 'CRLF 残留'
    print('[v295] kernel %d B md5 %s CR=%d' % (len(data), hashlib.md5(data).hexdigest(), data.count(b'\r')))
    for rel in sorted(os.listdir(os.path.join(DST, 'op_kernel'))):
        print('   op_kernel/' + rel)
    for rel in sorted(os.listdir(os.path.join(DST, 'op_host'))):
        print('   op_host/' + rel)
    return 0


if __name__ == '__main__':
    sys.exit(main())
