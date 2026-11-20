# -*- coding: utf-8 -*-
"""v294-ptrcheck：v284-rowevery 的单变量派生（第 107 炮，A 项 = ptr 完整性判据）。

唯一语义改动：探针块的值从恒 `i` 换成 `pytrue ? i : -2`，其中
    pytrue = probe && by > 0 && py[0] == 0 && py[by] == m
其余逐字节与 v284 相同（探针形状、门控、扫描、写入位置全部不动）。
用例 1 安全：probe = !(bx<=1 && by<=1 && m*k==2400) 关着 ⇒ 该块一次不执行。
"""
import hashlib
import io
import os
import shutil
import sys

SRC = r'ops/radius/v284-rowevery'
DST = r'ops/radius/v294-ptrcheck'
KERNEL = 'op_kernel/radius.cpp'

REPL = [
    # ---- R1: 形参表加一个 bool ----
    (
        '                     float r2, int64_t k, bool ignSame, bool probe,\n',
        '                     float r2, int64_t k, bool ignSame, bool probe, bool pytrue,\n',
        'R1 signature',
    ),
    # ---- R2: 探针块的值换成布尔结果（形状不动） ----
    (
        '    if (probe) {\n'
        '        for (int64_t c = 0; c < k; ++c) {\n'
        '            o0[slot + c] = i;\n'
        '            o1[slot + c] = -2;\n'
        '        }\n'
        '    }\n',
        '    if (probe) {\n'
        '        const int64_t v0 = pytrue ? i : -2;   // [v294] 判据成立 ⇒ i；否则永不命中的 -2\n'
        '        for (int64_t c = 0; c < k; ++c) {\n'
        '            o0[slot + c] = v0;\n'
        '            o1[slot + c] = -2;\n'
        '        }\n'
        '    }\n',
        'R2 probe value',
    ),
    # ---- R3: 调用点传判据 ----
    (
        '                                  a.probe, a.o0, a.o1);\n',
        '                                  a.probe, pytrue, a.o0, a.o1);\n',
        'R3 call site',
    ),
    # ---- R4: 判据求值（放在循环之前；probe 关时短路，不读 py） ----
    (
        '    for (int64_t i = a.q0; i < a.q1; ++i) {\n'
        '        // 批边界只前进：i 单调 ⇒ b 单调\n',
        '    // [v294] ptr 完整性判据（第 107 炮 A 项）：只问一个布尔 ——\n'
        '    //   y 方向 ptr 是否与题面 L267 「ptr_y[By] = M」+ 0 基一致：\n'
        '    //     py[0] == 0  且  py[by] == m.\n'
        '    //   探针形状与 v284 逐字节相同（全槽 row0、row1 恒 -2），只把值换成 pytrue ? i : -2\n'
        '    //   ⇒ 读数 0.475（= v284 原值）⇒ 判据成立；读数 0 ⇒ 判据不成立。\n'
        '    //   用例 1 安全：probe=false ⇒ 短路在前，py 一次都不读。\n'
        '    const bool pytrue = a.probe && (a.by > 0) && (a.py[0] == 0) && (a.py[a.by] == a.m);\n'
        '    for (int64_t i = a.q0; i < a.q1; ++i) {\n'
        '        // 批边界只前进：i 单调 ⇒ b 单调\n',
        'R4 condition',
    ),
    # ---- R5: 顶部 ★ 注释（v284 从 v280 带过来的陈旧说明）换成 v294 的 ----
    (
        '// ★ [v280] 相对 v279-halfsplit（第 94 炮）的**唯一语义改动**：`if (probe)` 分支的剖分点从"前半区（i*2 < m）"换成"后半区（i*2 >= m）"，其余逐字节相同 ⇒ 与 v279 构成一对可直接对读的镜像。\n',
        '// ★ [v294] 相对 v284-rowevery（第 99 炮）的**唯一语义改动**：探针块的值从恒 `i` 换成\n'
        '//   `pytrue ? i : -2`，判据 = `py[0] == 0 && py[by] == m`（ptr 完整性，题面 L267 / 0 基）。\n'
        '//   探针形状、门控、扫描、写入位置逐字节不动 ⇒ 读数只有两档：0.475（= v284）/ 0。\n',
        'R5 header',
    ),
    # ---- R6: 字段注释 ----
    (
        '    bool probe = false;  // [v280] 后半区探针：true ⇒ 后一半查询写 row0=i、其余 -2、row1 恒 -2\n',
        '    bool probe = false;  // [v294] ptr 完整性探针：true ⇒ 全槽 row0 = (判据成立 ? i : -2)、row1 恒 -2\n',
        'R6 field comment',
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
    print('[v294] kernel %d B md5 %s CR=%d' % (len(data), hashlib.md5(data).hexdigest(), data.count(b'\r')))
    for rel in sorted(os.listdir(os.path.join(DST, 'op_kernel'))):
        print('   op_kernel/' + rel)
    for rel in sorted(os.listdir(os.path.join(DST, 'op_host'))):
        print('   op_host/' + rel)
    return 0


if __name__ == '__main__':
    sys.exit(main())
