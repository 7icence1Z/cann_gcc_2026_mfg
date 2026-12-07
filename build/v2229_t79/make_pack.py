# -*- coding: utf-8 -*-
"""v2229-t79-combo 合成器：把两发正交改动 + 一条官方宏干净合到 v2221 底盘上。

三项（全部相对同一底盘 `v2221-s4pack-c4dma`，hunk 区间互不相交 ⇒ 可逐区间汇入）：
  ① `v2226-c3-break`  op_kernel/radius.cpp：PACKV + CIDMOV + HISTSCAN（`RadiusGlobalCSR`，仅 c3 档）
  ② `v2225-us4-lowb`  op_host/radius.cpp：SMALL_US 低 B `15/6` + `nq<=32` 兜底
                      op_kernel/radius.cpp：H3/H4/H6/H6b/H7（`RadiusSmallDirect` 薄路，仅 `SMALL_US=1`）
  ③ `#define K_MAX_SHAPE_DIM 0`（kernel 首行，`kernel_operator.h` 之前；真机先例
     `refs/others/code/op_kernel/linalg_pinv.cpp` L3）

不变量：本脚本只读三份既有包、只写新建的 `ops/radius/v2229-t79-combo/`；
        每个 hunk 逐区间断言，最后再用"反查 diff 只应剩对方那一套 hunk"证明零串扰。
"""
import difflib
import hashlib
import io
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
OPS = os.path.join(ROOT, 'ops', 'radius')
BASE = 'v2221-s4pack-c4dma'
A = 'v2226-c3-break'
B = 'v2225-us4-lowb'
DST = os.path.join(OPS, 'v2229-t79-combo')
FILES = ['op_host/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h', 'op_kernel/radius.cpp']

PREAMBLE = [
    '// ===== [v2229 · K_MAX_SHAPE_DIM] 官方 Medium 优先级优化：张量 trait 只保留 0 维 shape =====',
    '//   官方文档（算子实践 · 性能优化 · Tiling/ShapeInfo）建议：`ShapeInfo` 每个张量都要初始化',
    '//   `K_MAX_SHAPE_DIM` 维的 shape/stride 元数据；本内核 247 个张量构造点全是 1–2 维视图，',
    '//   用不到更高维 ⇒ 置 0 直接省掉这部分标量初始化。真机先例（同平台真实提交）：',
    '//   `refs/others/code/op_kernel/linalg_pinv.cpp` L3 逐字同形，且就在 `#include "kernel_operator.h"` 之前。',
    '//   ⚠️ 必须在 `kernel_operator.h` **之前**定义，否则不生效（头文件里已按它定长）。',
    '#define K_MAX_SHAPE_DIM 0',
    '',
]


def read(pkg, rel):
    with io.open(os.path.join(OPS, pkg, rel.replace('/', os.sep)), encoding='utf-8', newline='') as f:
        return f.read()


def hunks(base_l, new_l):
    sm = difflib.SequenceMatcher(None, base_l, new_l, autojunk=False)
    return [(a0, a1, b0, b1) for tag, a0, a1, b0, b1 in sm.get_opcodes() if tag != 'equal']


def stats(base_l, new_l, hs):
    return (len(hs), sum(b1 - b0 for _, _, b0, b1 in hs), sum(a1 - a0 for a0, a1, _, _ in hs))


def merge(base_l, new_l_pair):
    """把多个 (new_lines, hunks) 按区间汇入 base_l；断言区间互不相交。"""
    edits = []
    for tag, new_l, hs in new_l_pair:
        for a0, a1, b0, b1 in hs:
            edits.append((a0, a1, new_l[b0:b1], tag))
    edits.sort(key=lambda e: (e[0], e[1]))
    for i in range(1, len(edits)):
        assert edits[i - 1][1] <= edits[i][0], \
            '区间相交: %s %s' % (edits[i - 1][:2], edits[i][:2])
    out = []
    cur = 0
    for a0, a1, rep, tag in edits:
        out.extend(base_l[cur:a0])
        out.extend(rep)
        cur = a1
    out.extend(base_l[cur:])
    return out, edits


def md5(t):
    return hashlib.md5(t.encode('utf-8')).hexdigest()


def main():
    tot = 0
    print('== ① 读三份包 ==')
    for rel in FILES:
        base_t = read(BASE, rel)
        a_t = read(A, rel)
        b_t = read(B, rel)
        base_l, a_l, b_l = base_t.split('\n'), a_t.split('\n'), b_t.split('\n')
        hs_a = hunks(base_l, a_l) if a_t != base_t else []
        hs_b = hunks(base_l, b_l) if b_t != base_t else []
        if not hs_a and not hs_b:
            out_t = base_t
            print('  %-30s 三包逐字节相同（直通）' % rel)
        else:
            pair = []
            if hs_a:
                pair.append(('①v2226', a_l, hs_a))
            if hs_b:
                pair.append(('②v2225', b_l, hs_b))
            merged_l, edits = merge(base_l, pair)
            if rel == 'op_kernel/radius.cpp':
                merged_l = PREAMBLE + merged_l
            out_t = '\n'.join(merged_l)
            sa = stats(base_l, a_l, hs_a)
            sb = stats(base_l, b_l, hs_b)
            print('  %-30s ① %d hunk(+%d/-%d)  ② %d hunk(+%d/-%d)  合计 %d 区间'
                  % (rel, sa[0], sa[1], sa[2], sb[0], sb[1], sb[2], len(edits)))
            # ---- 零串扰反查 ----
            nopre = '\n'.join(merged_l[len(PREAMBLE):] if rel == 'op_kernel/radius.cpp' else merged_l)
            m_l = nopre.split('\n')
            if hs_a:
                chk = hunks(a_l, m_l) if rel == 'op_kernel/radius.cpp' else hunks(a_l, m_l)
                s = stats(a_l, m_l, chk)
                assert s[1] == sb[1] and s[2] == sb[2] and s[0] == sb[0], \
                    '反查①失败: 合成包 vs v2226 应只剩 v2225 那套 hunk，实测 %s vs %s' % (s, sb)
                print('       反查：vs ①%s 只剩 ② 那套 hunk ✓ (%d hunk +%d/-%d)' % (A, s[0], s[1], s[2]))
            if hs_b:
                chk = hunks(b_l, m_l)
                s = stats(b_l, m_l, chk)
                assert s[1] == sa[1] and s[2] == sa[2] and s[0] == sa[0], \
                    '反查②失败: 合成包 vs v2225 应只剩 v2226 那套 hunk，实测 %s vs %s' % (s, sa)
                print('       反查：vs ②%s 只剩 ① 那套 hunk ✓ (%d hunk +%d/-%d)' % (B, s[0], s[1], s[2]))
        os.makedirs(os.path.join(DST, os.path.dirname(rel).replace('/', os.sep)), exist_ok=True)
        with io.open(os.path.join(DST, rel.replace('/', os.sep)), 'w', encoding='utf-8', newline='\n') as f:
            f.write(out_t)
        nb = len(out_t.encode('utf-8'))
        tot += nb
        if not hs_a and not hs_b:
            assert out_t == base_t, '%s 应与底盘逐字节相同' % rel
        print('     %-32s %7d B  md5 %s  CR=%d  LF=%d' % (rel, nb, md5(out_t), out_t.count('\r'), out_t.count('\n')))
    print('\n4 文件合计 %d B（红线 < 390000，余 %d）' % (tot, 390000 - tot))
    print('RESULT: WROTE %s' % DST)


if __name__ == '__main__':
    main()
