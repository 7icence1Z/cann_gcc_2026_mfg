# -*- coding: utf-8 -*-
"""v681-qtile8 生成器（本脚本只新建 ops/radius/v681-qtile8/**，不碰任何既有文件）。

血统：`ops/radius/v648-finegate`（整目录复制）⇒ 与 v680-qtile1 的**唯一差别**：
  ① `QTILE_W` 1 → 8；
  ② `QT` 由常量改为**运行期门** `segGate ? QTILE_W : 1`。

门用 host 侧已有的量（kernel 里 L995 就在用，真机跑过的同一个量）：
    segGate = ((qs1 - qs0) * a.k > 4096)        // 每核查询数 × K
判题 8 格里只有 c4 / c5 能过（c1 k=32×3.75、c3/c6 k<64 且每核查询数小、c2/c8 每核 1 条、c7 k<64）。
门关 ⇒ `QT == 1` ⇒ 循环蛋退化、与 v648 逐位等价（比 `return false` 更强：连函数都不换）。

生成纪律：一律 `newline='\n'`；写完自检 `\r\n` 计数必须为 0。
"""
import io
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v648-finegate')
DST = os.path.join(ROOT, 'ops', 'radius', 'v681-qtile8')
KREL = 'op_kernel/radius.cpp'

QTILE_W = 8
QT_EXPR = 'segGate ? QTILE_W : 1'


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

    a1 = 'constexpr int64_t GRID_QMAX   = 512;    // 一次驻留 UB 的查询数（更多则分轮，逐轮重建网格）'
    assert s.count(a1) == 1
    s = s.replace(a1, a1 + (
        '\n// ===== [v681 · 本包唯一变量] 查询内层 tile 宽 =====\n'
        '// 大 m 格（c4/c5：每核查询数×K > 4096）开 8；其余形状 QT 退回 1 ⇒ 与 v648 逐位等价。\n'
        'constexpr int64_t QTILE_W = %d;' % QTILE_W))

    a2 = '    const bool segGate = ((qs1 - qs0) * a.k > (int64_t)4096);'
    assert s.count(a2) == 1
    s = s.replace(a2, a2 + (
        '\n    // [v681] 唯一变量：tile 宽由**既有** segGate 打开（host 量：每核查询数 × K）。\n'
        '    //   门关 ⇒ 1（与 v648 单层循环逐位等价）；门开 ⇒ 8。\n'
        '    const int64_t QT = %s;' % QT_EXPR))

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
    head = ('            // ===== [v681 · 本包唯一变量] 查询内层 tile 化（门开 QT = 8，门关 QT = 1）=====\n'
            '            //   扫描序不变：外层 qt 升序、内层 q 升序 ⇒ 候选仍按 x 升序、块内 lane 升序。\n'
            '            //   ⚠️ 体里仍是**逐条查询**一次整宽向量调用（NB=2048 lane）：本包只把循环蛋 tile 化，\n'
            '            //   不跨查询合并向量调用（合并会让单次调用变窄 8 倍，见 NOTES §3 的 no-win 论证）。\n'
            '            for (int64_t qt = 0; qt < nq; qt += QT) {\n'
            '                const int64_t qe = ((qt + QT) < nq) ? (qt + QT) : nq;\n')
    close = '            }\n'
    s = s[:j0] + head + body + close + s[i1:]

    assert s.count('for (int64_t qt = 0; qt < nq; qt += QT)') == 1
    assert s.count('for (int64_t q = qt; q < qe; ++q)') == 1
    assert s.count('for (int64_t q = 0; q < nq; ++q)') == n_qloop - 1
    wr(p, s)

    raw = open(p, 'rb').read()
    print('dst      : %s' % os.path.relpath(DST, ROOT))
    print('kernel   : %d B (v648 = 145732 B, delta %+d)'
          % (len(raw), len(raw) - 145732))
    print('CRLF     : %d  (必须 0)' % raw.count(b'\r\n'))
    print('LF lines : %d' % raw.count(b'\n'))
    assert raw.count(b'\r\n') == 0
    for rel in ('op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h',
                'op_host/radius.cpp', 'CMakeLists.txt'):
        b = open(os.path.join(DST, rel), 'rb').read()
        assert b.count(b'\r\n') == 0, rel
    print('other files: CRLF = 0 (5 个)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
