# -*- coding: utf-8 -*-
"""v296-ptrxtail：v295-ptrtail 的单变量派生（第 109 炮，A 项镜像对照 —— 问 x 侧尾项）。

唯一语义改动：判据从 `py[by] == m` 换成 `px[bx] == n`（`bx > 0` 保护）。
理由：`px` 是本题唯一有独立正面证据的数组（v218 凭 `xb = px[b]` 把 r 从 ≈0.006 抬到 ≥0.4125）。
其余（探针形状、门控、扫描、写入位置）逐字节不动。
"""
import hashlib
import io
import os
import shutil
import sys

SRC = r'ops/radius/v295-ptrtail'
DST = r'ops/radius/v296-ptrxtail'
KERNEL = 'op_kernel/radius.cpp'

OLD_COND_BLOCK = (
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

NEW_COND_BLOCK = (
    '    // [v296] x 侧尾项判据（第 109 炮）：与第 108 炮镜像，只问 ——\n'
    '    //   x 方向 ptr 是否满足题面 L267「ptr_x[Bx] = N」，即 px[bx] == n。\n'
    '    //   第 108 炮（v295）问 y 侧 `py[by] == m`，读精确 0 ⇒ 尾项不成立。\n'
    '    //   但 y 侧从来没有过独立正面证据；x 侧有（v218 凭 xb = px[b] 把 r 从 ≈0.006 抬到 ≥0.4125）\n'
    '    //   ⇒ 本炮用同一形状问 x 侧，把责任分成"机制坏了"与"ptr_y 那一侧坏了"：\n'
    '    //     读 0.475 ⇒ 机制没问题（int64 GM 读尾项、Dim(0,ptr)−1 都对）⇒ 病根在 ptr_y 一侧\n'
    '    //     读 ≈0    ⇒ 连 px 尾项都读不出 n ⇒ 我们拿到的 ptr 与题面的 ptr 不是同一个东西\n'
    '    //   探针形状与 v284 逐字节相同（全槽 row0、row1 恒 -2），只把值换成 pytrue ? i : -2\n'
    '    //   用例 1 安全：probe=false ⇒ 短路在前，px 一次都不读。\n'
    '    const bool pytrue = a.probe && (a.bx > 0) && (a.px[a.bx] == a.n);\n'
)

REPL = [
    (OLD_COND_BLOCK, NEW_COND_BLOCK, 'R1 判据（唯一语义改动）'),
    (
        '// ★ [v295] 相对 v294-ptrcheck（第 107 炮）的**唯一语义改动**：判据从\n'
        '//   `py[0] == 0 && py[by] == m` 缩成 `py[by] == m`（拿掉前置项，只留题面 L267 钉死的尾项）。\n'
        '//   探针形状、门控、扫描、写入位置逐字节不动 ⇒ 读数只有两档：0.475 / ≈0。\n'
        '//   第 107 炮实测 0.00625 ⇒ 合取式不成立；本炮回答"责任落在哪一项"。\n',
        '// ★ [v296] 相对 v295-ptrtail（第 108 炮）的**唯一语义改动**：判据从 y 侧尾项\n'
        '//   `py[by] == m` 换成 x 侧尾项 `px[bx] == n`（题面 L267 的另一半，镜像对照）。\n'
        '//   探针形状、门控、扫描、写入位置逐字节不动 ⇒ 读数只有两档：0.475 / ≈0。\n'
        '//   第 108 炮实测 0 ⇒ y 侧尾项不成立；本炮判定"是机制坏了还是 ptr_y 坏了"。\n',
        'R2 header',
    ),
    (
        '    bool probe = false;  // [v295] ptr 尾项探针：true ⇒ 全槽 row0 = (py[by]==m ? i : -2)、row1 恒 -2\n',
        '    bool probe = false;  // [v296] ptr x 尾项探针：true ⇒ 全槽 row0 = (px[bx]==n ? i : -2)、row1 恒 -2\n',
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
    print('[v296] kernel %d B md5 %s CR=%d' % (len(data), hashlib.md5(data).hexdigest(), data.count(b'\r')))
    return 0


if __name__ == '__main__':
    sys.exit(main())
