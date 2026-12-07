# -*- coding: utf-8 -*-
"""v680-qtile1 生成器（本脚本只新建 ops/radius/v680-qtile1/**，不碰任何既有文件）。

做什么：从 `ops/radius/v648-finegate` **整目录复制**，只把 `RadiusGridScan` 里那段
「按查询串行」的内层循环（L1262–L1346）包进一层 tile 循环：

    for (qt = 0; qt < nq; qt += QT)              // 新增
      for (q = qt; q < qe; ++q)                  // 原来的 for q
        <原内层体，逐字不变，只整体缩进 4 空格>

`QTILE_W = 1` ⇒ `QT == 1` ⇒ 外层每次只跑一条查询，两层循环蛋退化成原状
⇒ 语义应当**逐字节**等于 v648（这一步的目的就是把"我对 UB 槽位 / 每查询 cnt / first-K /
GatherMask 返回值 / 写回偏移"的理解做成可回滚的基线，而不是变快）。

生成纪律：一律 `newline='\n'`；写完自检 `\r\n` 计数必须为 0。
"""
import io
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v648-finegate')
DST = os.path.join(ROOT, 'ops', 'radius', 'v680-qtile1')
KREL = 'op_kernel/radius.cpp'

QTILE_W = 1
QT_EXPR = 'QTILE_W'


def rd(p):
    with io.open(p, encoding='utf-8', newline='') as f:
        return f.read()


def wr(p, s):
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)


def main():
    assert os.path.isdir(SRC), SRC
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    p = os.path.join(DST, KREL)
    s = rd(p)
    assert '\r\n' not in s, '源文件本身不是 LF'
    assert s.count('\n') == 2315
    n_qloop = s.count('for (int64_t q = 0; q < nq; ++q)')

    # ---- ① tile 宽常量（挂在 GRID_QMAX 后面，不动任何既有槽/常量）----
    a1 = 'constexpr int64_t GRID_QMAX   = 512;    // 一次驻留 UB 的查询数（更多则分轮，逐轮重建网格）'
    assert s.count(a1) == 1
    s = s.replace(a1, a1 + (
        '\n// ===== [v680 · 本包唯一变量] 查询内层 tile 宽 =====\n'
        '// 1 ⇒ 外层循环每轮只放一条查询，整个 tile 循环蛋与 v648 逐位等价（本包只证结构，不变快）。\n'
        'constexpr int64_t QTILE_W = %d;' % QTILE_W))

    # ---- ② 本函数内的 QT（与 v648 的 segGate 同一作用域，之后 v681 只改这一行）----
    a2 = '    const bool segGate = ((qs1 - qs0) * a.k > (int64_t)4096);'
    assert s.count(a2) == 1
    s = s.replace(a2, a2 + (
        '\n    // [v680] 查询内层 tile 宽；= 1 时下面的两层循环蛋与 v648 的单层循环逐位等价。\n'
        '    const int64_t QT = %s;' % QT_EXPR))

    # ---- ③ 把「逐查询」内层包进 tile 循环（体只缩进，不改一个字符）----
    m0 = '            // ---- 逐查询：一次稠密向量扫描 + 位压缩 + 压缩下标（零标量复核）----'
    assert s.count(m0) == 1
    j0 = s.index(m0)
    hdr_old = '            for (int64_t q = 0; q < nq; ++q) {'
    j = s.find(hdr_old, j0)
    assert j > 0 and j - j0 < 200, (j, j0)
    tail = '            PipeBarrier<PIPE_V>();\n            SetFlag<HardEvent::V_MTE2>(1);'
    assert s.count(tail) == 1
    i1 = s.index(tail)
    assert i1 > j
    body = s[j:i1]
    assert body.rstrip().endswith('}')
    body = body.replace(hdr_old, '            for (int64_t q = qt; q < qe; ++q) {', 1)
    body = '\n'.join(('    ' + l if l.strip() else l) for l in body.split('\n'))
    head = ('            // ===== [v680 · 本包唯一变量] 查询内层 tile 化（QT = 1 ⇒ 与 v648 逐位等价）=====\n'
            '            //   扫描序不变：外层 qt 升序、内层 q 升序 ⇒ 候选仍按 x 升序、块内 lane 升序，\n'
            '            //   first-K 截断 / 空槽 (-1,-1) / ignore_same_index 全部沿用原语句。\n'
            '            for (int64_t qt = 0; qt < nq; qt += QT) {\n'
            '                const int64_t qe = ((qt + QT) < nq) ? (qt + QT) : nq;\n')
    close = '            }\n'
    s = s[:j0] + head + body + close + s[i1:]

    assert s.count('for (int64_t qt = 0; qt < nq; qt += QT)') == 1
    assert s.count('for (int64_t q = qt; q < qe; ++q)') == 1
    # 既有同形循环有 13 处（只有本函数 L1263 那一处被改写）；改写后必须恰少一处
    assert s.count('for (int64_t q = 0; q < nq; ++q)') == n_qloop - 1
    wr(p, s)

    # ---- 生成后自检 ----
    raw = open(p, 'rb').read()
    print('dst      : %s' % os.path.relpath(DST, ROOT))
    print('kernel   : %d B (v648 = 145732 B, delta %+d)'
          % (len(raw), len(raw) - 145732))
    print('CRLF     : %d  (必须 0)' % raw.count(b'\r\n'))
    print('LF lines : %d' % raw.count(b'\n'))
    assert raw.count(b'\r\n') == 0
    # 复制过来的其它文件也必须是 LF 干净
    for rel in ('op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h',
                'op_host/radius.cpp', 'CMakeLists.txt'):
        b = open(os.path.join(DST, rel), 'rb').read()
        assert b.count(b'\r\n') == 0, rel
    print('other files: CRLF = 0 (5 个)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
