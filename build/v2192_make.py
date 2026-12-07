# -*- coding: utf-8 -*-
"""v2192-ms-tail3del 的建包器。

血统：`v2188-c3-bulkarm`（T66 已验证：c3 −1.8 µs、us4 零代码税）
      ＋ `v2177-s5-tail3del`（定长尾三连删：as=al64 / bulk=&~7 / cst[28] 缓存）

做法：整目录复制 `v2188` 的 4 个上传文件（二进制逐字节），然后只对
`op_kernel/radius.cpp` 施加 `v2177` 相对 `v2136` 的 **5 个 hunk**（4 处替换 + 1 处插入）。
这 5 个 hunk 的「旧行 / 新行」全部**从 v2177 与 v2136 的实际 diff 里取**，不手抄，避免空白/注释漂移。

断言（建完即自检，任何一条不满足就拒绝落盘）：
  A. 三个非 kernel 文件与 v2188 **逐字节相同**；
  B. `difflib(v2136, v2177)` 与 `difflib(v2188, v2192)` 的 5 个 hunk **old/new 文本逐行相同**；
  C. `difflib(v2177, v2192)` 恰好只剩 v2188 的那 1 个 hunk（−1/+2，L4703）；
  D. 产物的 CRLF=0、裸 CR=0、UTF-8 可解码。

用法：python -X utf8 -B build/v2192_make.py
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
BASE = os.path.join(OPS, 'v2188-c3-bulkarm')       # 父包
TAIL = os.path.join(OPS, 'v2177-s5-tail3del')      # 机制来源
ORIG = os.path.join(OPS, 'v2136-c2-thin-unlock')   # v2177 的父包（三方对账用）
PKG = os.path.join(OPS, 'v2192-ms-tail3del')

KERN = 'op_kernel/radius.cpp'
UPL = [KERN, 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']


def md5b(b):
    return hashlib.md5(b).hexdigest()


def rd(p):
    return io.open(p, 'rb').read()


def lines_of(p):
    raw = rd(p)
    assert b'\r' not in raw, p + ' 含 CR'
    return raw.decode('utf-8').split('\n')


def hunks(a, b):
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return [(tag, i1, i2, j1, j2) for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag != 'equal']


def main():
    if os.path.exists(PKG):
        raise SystemExit('目标已存在（拒绝覆盖）：' + PKG)

    # 0) 血统 md5 先核，防并发串味
    base_md5 = {rel: md5b(rd(os.path.join(BASE, rel))) for rel in UPL}
    print('父包 v2188 四文件 md5（现核）：')
    for rel in UPL:
        print('  %-30s %s' % (rel, base_md5[rel]))
    assert base_md5[KERN] == '34c88663708d40e868ef25e749d9e359', 'v2188 kernel 不是 T66 那一版'
    assert base_md5['op_host/radius.cpp'] == '3a9117f4cbec71b55c9dc38203abcd38'
    assert base_md5['op_kernel/radius_tiling.h'] == '1036a15004028cf2b3069319c56a7618'
    assert base_md5['op_kernel/tiling_key_radius.h'] == 'afada4ae46bf3485043760dd0bd40bde'

    # 1) 目录/三文件：二进制复制
    os.makedirs(os.path.join(PKG, 'op_kernel'), exist_ok=True)
    os.makedirs(os.path.join(PKG, 'op_host'), exist_ok=True)
    for rel in UPL:
        if rel == KERN:
            continue
        dst = os.path.join(PKG, rel)
        shutil.copyfile(os.path.join(BASE, rel), dst)
        a = rd(os.path.join(BASE, rel))
        b = rd(dst)
        assert a == b, '复制不逐字节相同：' + rel
        print('  copy  %-30s %7d B  md5 %s' % (rel, len(b), md5b(b)))

    # 2) 取 v2177 的 5 个 hunk（old/new 文本逐行）
    L_orig = lines_of(os.path.join(ORIG, KERN))
    L_tail = lines_of(os.path.join(TAIL, KERN))
    L_base = lines_of(os.path.join(BASE, KERN))
    tail_hunks = hunks(L_orig, L_tail)
    assert len(tail_hunks) == 5, 'v2177 的 hunk 数不是 5：%d' % len(tail_hunks)
    print('\nv2177 的 5 个 hunk（从 v2136→v2177 实际 diff 取出）：')
    for k, (tag, i1, i2, j1, j2) in enumerate(tail_hunks):
        print('  #%d %-8s base[%d:%d] tail[%d:%d]  −%d/+%d  old_first=%r'
              % (k, tag, i1 + 1, i2 + 1, j1 + 1, j2 + 1, i2 - i1, j2 - j1,
                 (L_orig[i1] if i2 > i1 else '')[:58]))

    # 3) 按 hunk 顺序把「旧行序列」在 v2188 上唯一定位并替换（插入 hunk 用前后锚点）
    L_new = list(L_base)
    delta = 0  # 已插入行数（只影响打印行号，不参与定位）
    for k, (tag, i1, i2, j1, j2) in enumerate(tail_hunks):
        old = L_orig[i1:i2]
        new = L_tail[j1:j2]
        if not old:  # 纯插入：用 v2188 的锚点
            assert k == 0, '只允许第 1 个 hunk 是纯插入'
            anchor = '                int32_t so[28]; int32_t dof[28];'
            idx = [i for i, l in enumerate(L_new) if l == anchor]
            assert len(idx) == 1, '插入锚点不唯一：%r' % idx
            at = idx[0] + 1
            assert L_new[at] == '                int32_t s0 = 0, wrg = 0;', L_new[at]
            L_new[at:at] = new
            print('  apply #%d insert @ v2188 L%d (+%d)' % (k, at + 1, len(new)))
            continue
        # 替换：old 序列在 L_new 里必须恰 1 次（考虑第 1 个 hunk 已插入，后面仍唯一）
        hits = [i for i in range(len(L_new) - len(old) + 1) if L_new[i:i + len(old)] == old]
        assert len(hits) == 1, 'hunk #%d 旧序列命中 %d 次（须 1 次）' % (k, len(hits))
        at = hits[0]
        L_new[at:at + len(old)] = new
        print('  apply #%d replace @ v2188 L%d (−%d/+%d)' % (k, at + 1, len(old), len(new)))

    out = '\n'.join(L_new)
    raw_out = out.encode('utf-8')
    assert b'\r' not in raw_out, '产物含 CR'
    dstk = os.path.join(PKG, KERN)
    with io.open(dstk, 'w', encoding='utf-8', newline='\n') as f:
        f.write(out)

    # 4) 断言 A：三文件逐字节
    for rel in UPL[1:]:
        assert rd(os.path.join(PKG, rel)) == rd(os.path.join(BASE, rel)), rel
    print('\n✓ A. 三个非 kernel 文件与 v2188 逐字节相同')

    # 5) 断言 B：v2188→v2192 的 hunk 与 v2136→v2177 的 hunk 逐行相同
    L_2192 = lines_of(dstk)
    got = hunks(L_base, L_2192)
    assert len(got) == len(tail_hunks) == 5, '合并后 hunk 数 %d ≠ 5' % len(got)
    for k, (h1, h2) in enumerate(zip(tail_hunks, got)):
        _, i1, i2, j1, j2 = h1
        _, p1, p2, q1, q2 = h2
        assert L_orig[i1:i2] == L_base[p1:p2], 'hunk #%d 旧行不一致' % k
        assert L_tail[j1:j2] == L_2192[q1:q2], 'hunk #%d 新行不一致' % k
        print('✓ B#%d  old/new 逐行一致（v2188 L%d → v2192 L%d）' % (k, p1 + 1, q1 + 1))

    # 6) 断言 C：v2177→v2192 只剩 v2188 的那 1 个 hunk
    L_77 = lines_of(os.path.join(TAIL, KERN))
    got2 = hunks(L_77, L_2192)
    assert len(got2) == 1, 'v2177→v2192 hunk 数 %d ≠ 1' % len(got2)
    tag, i1, i2, j1, j2 = got2[0]
    assert (tag, i2 - i1, j2 - j1) == ('replace', 1, 2), (tag, i2 - i1, j2 - j1)
    assert L_77[i1].startswith('            if (qsArm) { spOK = false; }'), L_77[i1]
    assert L_2192[j1].startswith('            // [v2188] 保留 spOK：'), L_2192[j1]
    assert L_2192[j1 + 1].startswith('            //         改为优先走整池排序'), L_2192[j1 + 1]
    print('✓ C. v2177→v2192 只剩 v2188 的 1 个 hunk（−1/+2，L%d）' % (i1 + 1))
    print('      − %s' % L_77[i1])
    print('      + %s' % L_2192[j1])
    print('      + %s' % L_2192[j1 + 1])

    # 7) 断言 D：编码与体积
    b = rd(dstk)
    assert b.count(b'\r\n') == 0 and b.count(b'\r') == 0
    tot = sum(len(rd(os.path.join(PKG, rel))) for rel in UPL)
    assert tot < 390000, tot
    print('\n✓ D. 4 文件合计 %d B < 390000；CRLF=0 / 裸 CR=0' % tot)
    print('  kernel %d B  md5 %s  lines=%d' % (len(b), md5b(b), len(L_2192)))
    print('RESULT: MADE %s' % PKG)
    return 0


if __name__ == '__main__':
    sys.exit(main())
