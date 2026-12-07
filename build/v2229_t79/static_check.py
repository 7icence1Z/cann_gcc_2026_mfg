# -*- coding: utf-8 -*-
"""v2229-t79-combo 静态红线检查（只读、不编译）。

七个截面：
  ① 提交面：4 文件总字节 < 390000、逐文件 CRLF=0、无 <0x20 控制字符、UTF-8 可解；
  ② `workspace` 严格 0；
  ③ `noinline` 计数与底盘一致（5）；
  ④ 禁用原语/禁用宏逐条为 0 或与底盘等量（只许出现在注释里）；
  ⑤ `SyncAll` 只在外层（唯一真实调用缩进 = 4，且全文件只此一处）；
  ⑥ diff 账目干净：合成包 vs 底盘 = ① 那套 + ② 那套 + 顶部宏，**逐区间可回指**（零串扰、零夹带）；
  ⑦ `K_MAX_SHAPE_DIM 0` 恰好一条、位于 `#include "kernel_operator.h"` 之前。
"""
import difflib
import io
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
OPS = os.path.join(ROOT, 'ops', 'radius')
BASE = 'v2221-s4pack-c4dma'
A = 'v2226-c3-break'
B = 'v2225-us4-lowb'
PKG = 'v2229-t79-combo'
FILES = ['op_host/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h', 'op_kernel/radius.cpp']
LIMIT = 390000

BANNED = ['PRINTF', 'getenv', 'Select(', 'Muls<int32_t>', 'Muls<int32_t>',
          'Duplicate<int64_t>', 'And<uint8_t>', 'And<int32_t>', 'Or<uint16_t>',
          'CAST_FLOOR']
fails = []


def ck(cond, msg):
    if cond:
        print('  ok   ' + msg)
    else:
        print('  FAIL ' + msg)
        fails.append(msg)


def rd(pkg, rel, nl=''):
    p = os.path.join(OPS, pkg, rel.replace('/', os.sep))
    with io.open(p, 'r', encoding='utf-8', newline=nl) as f:
        return f.read()


def hunks(a, b):
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return [(x[0], x[1], x[2], x[3], x[4]) for x in sm.get_opcodes() if x[0] != 'equal']


print('=' * 96)
print('v2229-t79-combo 静态红线（1/7 提交面）')
tot = 0
for rel in FILES:
    p = os.path.join(OPS, PKG, rel.replace('/', os.sep))
    b = open(p, 'rb').read()
    tot += len(b)
    t = b.decode('utf-8')
    bad = [hex(ord(c)) for c in t if ord(c) < 0x20 and c not in '\n\t']
    print('  %-32s %7d B  CR=%d  ctrl=%s' % (rel, len(b), b.count(b'\r'), bad or '[]'))
    ck(b.count(b'\r') == 0, '%s CRLF=0' % rel)
    ck(not bad, '%s 无控制字符' % rel)
ck(tot < LIMIT, '4 文件合计 %d B < %d（余 %d）' % (tot, LIMIT, LIMIT - tot))

print('\n(2/7 workspace)')
host = rd(PKG, 'op_host/radius.cpp')
ck('currentWorkspace[0] = 0;' in host, 'host 里有 `currentWorkspace[0] = 0;`')
ck(host.count('GetWorkspaceSizes') == 1, '`GetWorkspaceSizes` 只出现 1 次（%d）' % host.count('GetWorkspaceSizes'))
import re
ws = [m.group(0) for m in re.finditer(r'currentWorkspace\[0\]\s*=\s*[^;]+;', host)]
ck(ws == ['currentWorkspace[0] = 0;'], '唯一赋值必须是 0：%s' % ws)

print('\n(3/7 noinline)')
kn = rd(PKG, 'op_kernel/radius.cpp')
cnt = {p: rd(p, 'op_kernel/radius.cpp').count('__attribute__((noinline))') for p in [BASE, A, B, PKG]}
print('  ', cnt)
ck(cnt[PKG] == 5, '合成包 noinline = %d（底盘 %d）' % (cnt[PKG], cnt[BASE]))
ck(cnt[PKG] == cnt[A] == cnt[B], '三包 noinline 计数一致（未新增/未删）')

print('\n(4/7 禁用原语)')
kn_base = rd(BASE, 'op_kernel/radius.cpp')


def only_comments(text, tok):
    """tok 的每一次出现都必须落在行内 `//` 之后。"""
    for l in text.split('\n'):
        i = l.find(tok)
        if i < 0:
            continue
        if l.find('//') < 0 or l.find('//') > i:
            return False, l.strip()[:80]
    return True, ''


for tok in ['PRINTF', 'getenv', '(float)(unsigned']:
    n = kn.count(tok)
    ck(n == 0, 'kernel 中 `%s` = 0（实测 %d）' % (tok, n))
    ck(host.count(tok) == 0, 'host 中 `%s` = 0' % tok)
for tok in ['CAST_FLOOR', 'Select(', 'Muls<int32_t>', 'Duplicate<int64_t>',
            'And<uint8_t>', 'And<int32_t>', 'Or<uint16_t>']:
    nb, npk = kn_base.count(tok), kn.count(tok)
    ok = npk == nb
    ck(ok, '`%s` 与底盘等量（%d vs %d）' % (tok, npk, nb))
    if npk:
        c, bad = only_comments(kn, tok)
        ck(c, '`%s` 只出现在注释里（违例行：%r）' % (tok, bad))

print('\n(5/7 SyncAll 作用域)')
for tok in ['AscendC::SyncAll()', 'DevSyncAll', 'SyncAll']:
    nb, npk = kn_base.count(tok), kn.count(tok)
    ck(npk == nb, '`%s` 出现次数与底盘一致（%d vs %d，未新增同步）' % (tok, npk, nb))
real = [i + 1 for i, l in enumerate(kn.split('\n'))
        if 'AscendC::SyncAll()' in l and not l.strip().startswith('//')]
ck(len(real) == 1, '真实 `AscendC::SyncAll()` 只有 1 处（L%d）' % (real[0] if real else -1))
if real:
    ln = kn.split('\n')[real[0] - 1]
    ck('struct DevSyncAll' in kn.split('\n')[real[0] - 2] or 'operator()() const' in ln,
       '它只在 `DevSyncAll` 仿函数体内（不在任何循环/阶段里）')
    ck('for (' not in kn.split('\n')[real[0] - 2], '紧邻上行不是 `for (` 循环头')

print('\n(6/7 diff 账目 / 零串扰)')
for rel in FILES:
    b_l = rd(BASE, rel).split('\n')
    m_l = rd(PKG, rel).split('\n')
    hs_m = hunks(b_l, m_l)
    if not hs_m:
        print('  %-30s 无差异（与底盘逐字节相同）' % rel)
        continue
    src = {}
    for tag, pkg in (('A', A), ('B', B)):
        s_l = rd(pkg, rel).split('\n')
        for tag0, a0, a1, b0, b1 in hunks(b_l, s_l):
            src.setdefault(tuple(s_l[b0:b1]), []).append((tag, b0 + 1, b1))
    added = dele = 0
    unmatched = []
    for tag, a0, a1, b0, b1 in hs_m:
        rep = tuple(m_l[b0:b1])
        if tag == 'insert' and a0 == 0:
            print('  %-30s [PREAMBLE] +%d 行（K_MAX_SHAPE_DIM 块）' % (rel, b1 - b0))
            continue
        hit = src.get(rep)
        if hit is None:
            unmatched.append((a0 + 1, a1, rep[:2]))
        added += b1 - b0
        dele += a1 - a0
    ck(not unmatched, '%s 全部 %d 个改动区间都能回指 ①/② 的源 hunk（未匹配 %d）'
       % (rel, len(hs_m), len(unmatched)))
    for u in unmatched:
        print('     未匹配 L%d..L%d %s' % u)
    print('     %s +%d/-%d 行；净 %+d 行' % (rel, added, dele, added - dele))

print('\n(7/7 K_MAX_SHAPE_DIM)')
lines = kn.split('\n')
defs = [(i + 1, l) for i, l in enumerate(lines) if l.strip().startswith('#define K_MAX_SHAPE_DIM')]
inc = [i + 1 for i, l in enumerate(lines) if l.strip() == '#include "kernel_operator.h"']
ck(len(defs) == 1, '`#define K_MAX_SHAPE_DIM` 恰好 1 条（%s）' % defs)
ck(defs and defs[0][1].strip() == '#define K_MAX_SHAPE_DIM 0', '取值 = 0：%r' % (defs[0][1].strip() if defs else None))
ck(defs and inc and defs[0][0] < inc[0], '位于首个 `kernel_operator.h` 之前（L%d < L%d）'
   % (defs[0][0] if defs else -1, inc[0] if inc else -1))
pre = lines[:defs[0][0] - 1] if defs else []
ck(all(l.strip() == '' or l.strip().startswith('//') for l in pre),
   '它之前只有注释/空行（真·文件首部定义，%d 行前导）' % len(pre))

print('\n' + '=' * 96)
if fails:
    print('RESULT: FAIL  (%d 项失败)' % len(fails))
    for f in fails:
        print('   - ' + f)
    sys.exit(1)
print('RESULT: PASS   (静态红线：0 项失败)')
