# -*- coding: utf-8 -*-
"""v2267-c4-soa 静态红线检查（只读、不编译）。

七个截面：
  ① 提交面：4 文件总字节 < 390000、逐文件 CRLF=0、无 <0x20 控制字符；
  ② `workspace` 严格 0（host 与底盘逐字节相同）；
  ③ `noinline` = 5（与底盘一致）；
  ④ 禁用原语：`PRINTF`/`getenv`/`(float)(unsigned` = 0；其余与底盘等量且只在注释里；
  ⑤ `SyncAll` 次数与底盘一致（本包零新增同步）；
  ⑥ diff 账目：其余 3 个文件与底盘逐字节相同；kernel 的**每一行新增都来自补丁器声明的
     A1..A7 文本**、**每一行删除都是 A7 换掉的那条投毒**（零串扰、零夹带）；
  ⑦ 新增原语的自查：`Duplicate(u.dd, -1.0f` 恰 1 处、无 `Duplicate` 到 int32 查询面、
     所有 `static_assert(... <= 192` 仍成立、`ubEndR <= 192512`。
"""
import difflib
import importlib.util
import io
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
OPS = os.path.join(ROOT, 'ops', 'radius')
BASE = 'v2265-c5-postS-ign'
PKG = 'v2267-c4-soa'
FILES = ['op_host/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h', 'op_kernel/radius.cpp']
LIMIT = 390000
fails = []


def ck(cond, msg):
    print(('  ok   ' if cond else '  FAIL ') + msg)
    if not cond:
        fails.append(msg)


def rd(pkg, rel, nl=''):
    with io.open(os.path.join(OPS, pkg, rel.replace('/', os.sep)), 'r', encoding='utf-8', newline=nl) as f:
        return f.read()


def hunks(a, b):
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return [x for x in sm.get_opcodes() if x[0] != 'equal']


def load_patcher():
    spec = importlib.util.spec_from_file_location(
        'ap2267', os.path.join(ROOT, 'build', 'v2267_soa', 'apply_2267.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


print('=' * 96)
print('v2267-c4-soa 静态红线（1/7 提交面）')
tot = 0
for rel in FILES:
    b = open(os.path.join(OPS, PKG, rel.replace('/', os.sep)), 'rb').read()
    tot += len(b)
    t = b.decode('utf-8')
    bad = [hex(ord(c)) for c in t if ord(c) < 0x20 and c not in '\n\t']
    print('  %-32s %7d B  CR=%d  ctrl=%s' % (rel, len(b), b.count(b'\r'), bad or '[]'))
    ck(b.count(b'\r') == 0, '%s CRLF=0' % rel)
    ck(not bad, '%s 无控制字符' % rel)
ck(tot < LIMIT, '4 文件合计 %d B < %d（余 %d，红线 16 字节/1 B 都要盯）' % (tot, LIMIT, LIMIT - tot))

print('\n(2/7 workspace)')
host = rd(PKG, 'op_host/radius.cpp')
ck(host == rd(BASE, 'op_host/radius.cpp'), 'host 与底盘 v2265 逐字节相同（本包不碰 host）')
ck('currentWorkspace[0] = 0;' in host, '`currentWorkspace[0] = 0;` 在')
ws = [m.group(0) for m in re.finditer(r'currentWorkspace\[0\]\s*=\s*[^;]+;', host)]
ck(ws == ['currentWorkspace[0] = 0;'], '唯一赋值必须是 0：%s' % ws)

print('\n(3/7 noinline)')
kn = rd(PKG, 'op_kernel/radius.cpp')
kn_base = rd(BASE, 'op_kernel/radius.cpp')
ck(kn.count('__attribute__((noinline))') == kn_base.count('__attribute__((noinline))') == 5,
   'noinline 计数与底盘一致（%d vs %d）' % (kn.count('__attribute__((noinline))'),
                                       kn_base.count('__attribute__((noinline))')))

print('\n(4/7 禁用原语)')


def only_comments(text, tok):
    for l in text.split('\n'):
        i = l.find(tok)
        if i < 0:
            continue
        if l.find('//') < 0 or l.find('//') > i:
            return False, l.strip()[:80]
    return True, ''


for tok in ['PRINTF', 'getenv', '(float)(unsigned', 'ArithProgression']:
    ck(kn.count(tok) == 0 and host.count(tok) == 0, '`%s` = 0（kernel %d / host %d）'
       % (tok, kn.count(tok), host.count(tok)))
for tok in ['CAST_FLOOR', 'Select(', 'Muls<int32_t>', 'Duplicate<int64_t>',
            'And<uint8_t>', 'And<int32_t>', 'Or<uint16_t>']:
    nb, npk = kn_base.count(tok), kn.count(tok)
    c, bad = only_comments(kn, tok)
    # 判据：真实代码用量与底盘一致；本包只在**注释**里提到它也算合格
    ck(npk == nb or (npk and c), '`%s` 与底盘等量或只出现在注释里（%d vs %d，注释-only=%s）'
       % (tok, npk, nb, c))
    if npk:
        ck(c, '`%s` 只出现在注释里（违例行：%r）' % (tok, bad))

print('\n(5/7 SyncAll / 同步原语)')
for tok in ['AscendC::SyncAll()', 'DevSyncAll', 'SyncAll']:
    nb, npk = kn_base.count(tok), kn.count(tok)
    ck(npk == nb, '`%s` 次数与底盘一致（%d vs %d）' % (tok, npk, nb))

print('\n(6/7 diff 账目（零串扰）)')
ap = load_patcher()
declared = set()
for name in ('A1_ADD', 'A2_ADD', 'A3_ADD', 'A4_ADD', 'A5_ADD', 'A6_ADD', 'A6_TAIL_ADD', 'A7_ADD'):
    for l in getattr(ap, name).split('\n'):
        declared.add(l)
removed = set([ap.A7_ANCHOR.strip()])
for rel in FILES:
    if rel != 'op_kernel/radius.cpp':
        ck(rd(PKG, rel) == rd(BASE, rel), '%s 与底盘逐字节相同' % rel)
        continue
    a = kn_base.split('\n')
    b = kn.split('\n')
    hs = hunks(a, b)
    ins, dele, smug = 0, 0, []
    for tag, a0, a1, b0, b1 in hs:
        for l in b[b0:b1]:
            ins += 1
            if l not in declared:
                smug.append(('+', b0 + 1, l[:100]))
        for l in a[a0:a1]:
            dele += 1
            if l.strip() not in removed:
                smug.append(('-', a0 + 1, l[:100]))
    print('     kernel: %d 个改动区间，+%d/-%d 行' % (len(hs), ins, dele))
    ck(not smug, 'kernel 的增删行 100 %% 可回指补丁器声明（夹带 %d）' % len(smug))
    for s in smug[:8]:
        print('     夹带 %s L%d %r' % s)
    # 每段新增里必须带 [v2267] 记号（人工复核时不漏区）
    tagcnt = sum(1 for l in b if '[v2267' in l)
    print('     `[v2267` 注释/记号 %d 条' % tagcnt)

print('\n(7/7 新增原语 / 选址自查)')
ck(kn.count('Duplicate(u.dd, -1.0f,') == kn_base.count('Duplicate(u.dd, -1.0f,') + 1,
   '`Duplicate(u.dd, -1.0f` = 底盘 %d 处 + 本包新增 1 处（float -1，不是 int32 混叠）'
   % kn_base.count('Duplicate(u.dd, -1.0f,'))
ck('Duplicate(ddI' not in kn and 'Duplicate(tmpI' not in kn, '没有任何 `Duplicate` 直接写 int32 查询面')
ck(kn.count('Gather(u.spA, u.ppx,') == 1 and kn.count('Gather(u.spB, u.ppy,') == 1, '池面 SoA 复制各 1 处')
ck(kn.count('pramp') > 0 and kn.count('qramp') > 0 and kn.count('pcast') > 0,
   '三张坡道都在（pramp %d / qramp %d / pcast %d 次）'
   % (kn.count('pramp'), kn.count('qramp'), kn.count('pcast')))
nss = re.findall(r'static_assert\(RadiusCsrUB<2>::(ubEndR|oQA|oCA|oRA)[^;]*;', kn)
ck(len(nss) >= 5, 'DD==2 选址 static_assert %d 条' % len(nss))
asserts = re.findall(r'static_assert\([^;]*<= (\d+)', kn)
ck(all(int(v) <= 192512 for v in asserts), '所有 `static_assert(... <= N)` 的 N ≤ 192512：%s' % sorted(set(asserts)))
ck('bool soaBase = soaBase0;' in kn and 'pcast.GetValue(511u)' in kn, '坡道自检（6 次 UB 标量读）在位')

print('\n(8/8 换行/体积复述)')
print('     4 文件：%s = %d B' % (' + '.join(os.path.basename(f) for f in FILES), tot))

print('\n' + '=' * 96)
if fails:
    print('RESULT: FAIL  (%d 项失败)' % len(fails))
    for f in fails:
        print('   - ' + f)
    sys.exit(1)
print('RESULT: PASS   (静态红线：0 项失败)')
