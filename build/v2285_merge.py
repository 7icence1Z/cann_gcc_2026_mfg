# -*- coding: utf-8 -*-
"""v2285-c3-c6-combo 生成器（三路纯并集合并，**只读既有包、只写新包**）。

血统：
  底座  v2278-c6-rowdirect  （kernel md5 1f7dc1a88d490dcbb7f4cbbad4a6c066）
  并入  v2281-c3-runsort     （kernel md5 870a8d346782a6a4d1d1835df361cdb6）
  合并基 v2265-c5-postS-ign  （kernel md5 94fe62d95b3e52ebaf3d16cc72872adb，6 135 行）

做法：分别算出 v2278 / v2281 相对基线的 opcode 列表，断言**逐 hunk 在基线坐标上互不重叠**，
然后一次性把两组 hunk 按基线顺序写回基线 ⇒ 输出 = 基线 + 两组改动（纯并集，无重排）。
自检（任一失败即不写文件）：
  ① 只贴 v2278 的 hunk ⇒ 逐字节等于 v2278；
  ② 只贴 v2281 的 hunk ⇒ 逐字节等于 v2281；
  ③ 输出 vs v2278 的 hunk 集合 == v2281 的 hunk 集合（内容逐行相同）；
  ④ 输出 vs v2281 的 hunk 集合 == v2278 的 hunk 集合。
写文件：UTF-8 无 BOM、纯 LF；host / radius_tiling.h / tiling_key_radius.h 从 v2278 逐字节复制。
"""
import io, os, sys, difflib, hashlib

BASE = r'ops\radius\v2265-c5-postS-ign\op_kernel\radius.cpp'
A = r'ops\radius\v2278-c6-rowdirect\op_kernel\radius.cpp'      # 底座
B = r'ops\radius\v2281-c3-runsort\op_kernel\radius.cpp'        # 并入
DST = r'ops\radius\v2285-c3-c6-combo'
SRC_FILES = ['op_host\\radius.cpp', 'op_kernel\\radius_tiling.h',
             'op_kernel\\tiling_key_radius.h']


def load(p):
    b = open(p, 'rb').read()
    if b.count(b'\r'):
        raise SystemExit('CR found in ' + p)
    if b[:3] == b'\xef\xbb\xbf':
        raise SystemExit('BOM in ' + p)
    return b.decode('utf-8').split('\n')


def hunks(base, cur):
    sm = difflib.SequenceMatcher(None, base, cur, autojunk=False)
    return [o for o in sm.get_opcodes() if o[0] != 'equal']


def apply_hunks(base, ops, only=None):
    out, prev = [], 0
    for k, (tag, i1, i2, j1, j2) in enumerate(ops):
        if only is not None and k not in only:
            continue
        out.extend(base[prev:i1])
        if tag in ('replace', 'insert'):
            out.extend(only_txt[k])
        prev = i2
    out.extend(base[prev:])
    return out


def sig(ops, cur):
    """hunk 集合的规范化签名：(tag, 被删行, 新增行) 的列表"""
    return [(t, tuple(cur[j1:j2]) if t in ('replace', 'insert') else ()) for (t, i1, i2, j1, j2) in ops]


def main():
    base = load(BASE)
    ka, kb = load(A), load(B)
    print('base %d lines md5 %s' % (len(base), hashlib.md5(open(BASE, 'rb').read()).hexdigest()))
    ha, hb = hunks(base, ka), hunks(base, kb)
    print('v2278 hunks %d ; v2281 hunks %d' % (len(ha), len(hb)))
    # 重叠检查
    clash = [(x, y) for x in [(o[1], o[2]) for o in ha]
             for y in [(o[1], o[2]) for o in hb]
             if x[0] < y[1] and y[0] < x[1]]
    if clash:
        raise SystemExit('HUNK CLASH: %r' % (clash,))
    print('overlap check: NONE (pure union ok)')

    global only_txt
    only_txt = {}
    # ① 只贴 v2278
    only_txt = {k: ka[j1:j2] for k, (t, i1, i2, j1, j2) in enumerate(ha)}
    if apply_hunks(base, ha) != ka:
        raise SystemExit('self-check 1 failed (v2278 replay)')
    # ② 只贴 v2281
    only_txt = {k: kb[j1:j2] for k, (t, i1, i2, j1, j2) in enumerate(hb)}
    if apply_hunks(base, hb) != kb:
        raise SystemExit('self-check 2 failed (v2281 replay)')
    # 合并
    both = sorted([(o, 'A') for o in ha] + [(o, 'B') for o in hb], key=lambda x: (x[0][1], x[0][2]))
    only_txt, out, prev = {}, [], 0
    for (tag, i1, i2, j1, j2), who in both:
        out.extend(base[prev:i1])
        if tag in ('replace', 'insert'):
            out.extend(ka[j1:j2] if who == 'A' else kb[j1:j2])
        prev = i2
    out.extend(base[prev:])
    merged = out
    print('merged %d lines' % len(merged))

    # ③ / ④ 交叉校验
    mh = hunks(ka, merged)
    ref_b = [(o[0], tuple(ka[o[3]:o[4]])) for o in mh]
    want_b = sorted((t, tuple(v)) for t, v in sig(hb, kb))
    got_b = sorted((t, v) for t, v in sig([(t, i1, i2, j1, j2) for (t, i1, i2, j1, j2) in mh], merged))
    if got_b != want_b:
        print('WARN: merged-vs-v2278 hunk signature != v2281 signature')
        for x in got_b:
            if x not in want_b:
                print('  only in merged:', x[0], [l[:80] for l in x[1]])
        for x in want_b:
            if x not in got_b:
                print('  only in v2281:', x[0], [l[:80] for l in x[1]])
        raise SystemExit('self-check 3 failed')
    mh2 = hunks(kb, merged)
    want_a = sorted((t, tuple(v)) for t, v in sig(ha, ka))
    got_a = sorted((t, v) for t, v in sig(mh2, merged))
    if got_a != want_a:
        print('WARN: merged-vs-v2281 hunk signature != v2278 signature')
        raise SystemExit('self-check 4 failed')
    print('cross-checks 3/4: OK (merged == v2278 + v2281 hunks)')

    # 写包
    for d in ('op_host', 'op_kernel'):
        p = os.path.join(DST, d)
        if not os.path.isdir(p):
            os.makedirs(p)
    txt = '\n'.join(merged)
    with io.open(os.path.join(DST, 'op_kernel', 'radius.cpp'), 'w',
                 encoding='utf-8', newline='\n') as f:
        f.write(txt)
    for rel in SRC_FILES:
        b = open(r'ops\radius\v2278-c6-rowdirect\\' + rel, 'rb').read()
        with open(os.path.join(DST, rel), 'wb') as f:
            f.write(b)
    print('\nwrote', DST)
    tot = 0
    for rel in ['op_host\\radius.cpp', 'op_kernel\\radius.cpp',
                'op_kernel\\radius_tiling.h', 'op_kernel\\tiling_key_radius.h']:
        p = os.path.join(DST, rel)
        b = open(p, 'rb').read()
        tot += len(b)
        print('  %-34s %8d B  md5 %s  CRLF %d' % (rel, len(b),
              hashlib.md5(b).hexdigest(), b.count(b'\r\n')))
    print('  4-file total = %d B  (< 389000: %s)' % (tot, tot < 389000))


if __name__ == '__main__':
    main()
