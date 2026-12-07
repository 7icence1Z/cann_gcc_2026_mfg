# -*- coding: utf-8 -*-
"""v2293 注释再瘦一刀：只压 v2293 自己新加的注释行（不动任何代码行），
把 4 文件总量从 386 038 B 压到 386 000 B 以下。"""
import io

P = r'ops\radius\v2293-flat-idx-unblock\op_kernel\radius.cpp'

SUBS = [
    ('    // [v2293] ignore_same_index 的"自身对"只在同一点集里存在（m==n）；否则父路径按 id 相等\n'
     '    //   剔除，核内按坐标剔除不是同一件事 ⇒ 仍拒。\n',
     '    // [v2293] ignSame 的"自身对"只在同一点集（m==n）里存在；否则父路径按 id 剔除。\n'),
    ('        // [v2293] 池超 PP 不再整格回退：池是 id 前缀，命中数够 kk 时逐查询校验即可（见内层）。\n',
     '        // [v2293] 池/候选是 id 前缀：超限不再整格回退，够 kk 就精确（见内层守卫）。\n'),
    ('    bool resTrunc = false;   // [v2293] 候选按 id 升序压实 ⇒ 超 RCAP 截断的是前缀\n',
     '    bool resTrunc = false;   // [v2293] 超 RCAP 只截前缀\n'),
    ('                    // [v2293] 自身点 d2 恒 == 0 ⇒ 纯 float 链毒成 +inf（不改掩码、不改 id 序）：\n'
     '                    //   0 -> 0 -> 0 -> -1 -> -3.4e38 -> -inf 号 -> 再乘一次得 +inf；非自身恒 0。\n',
     '                    // [v2293] 自身点 d2==0 ⇒ 纯 float 链毒成 +inf（不动掩码、不动 id 序）；非自身恒 0。\n'),
]

s = io.open(P, encoding='utf-8', newline='').read()
before = len(s.encode('utf-8'))
for a, b in SUBS:
    n = s.count(a)
    assert n == 1, 'miss %r hit=%d' % (a[:30], n)
    s = s.replace(a, b, 1)
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)

kb = io.open(P, 'rb').read()
print('kernel %d -> %d B  CRLF %d  BOM %s' % (before, len(kb), kb.count(b'\r\n'),
                                              kb[:3] == b'\xef\xbb\xbf'))
tot = len(kb)
for rel in ['op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']:
    n = len(io.open('ops/radius/v2293-flat-idx-unblock/' + rel, 'rb').read())
    tot += n
    print('  %-28s %d' % (rel, n))
print('4FILE TOTAL %d  margin %d' % (tot, 386000 - tot))
assert tot <= 386000, 'over budget'
