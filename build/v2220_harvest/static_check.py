# -*- coding: utf-8 -*-
"""v2220-harvest-pack 静态红线审计（v2217 级口径 + 三项改动的精确 diff 账）。

用法: python -B build/v2220_harvest/static_check.py
只读两个包，不写任何文件（除 stdout）。
"""
import difflib
import hashlib
import io
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
BASE = 'v2217-c4c5-ignlane'
PKG = 'v2220-harvest-pack'
FILES = ['op_host/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h', 'op_kernel/radius.cpp']
KERNEL = 'op_kernel/radius.cpp'
BANNED = ['PRINTF', 'getenv', 'Select(', 'Muls<int32_t>', 'Duplicate<int64_t>',
          'And<uint8_t>', 'And<int32_t>', 'Or<uint16_t>', 'CAST_FLOOR']
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

FAIL = []


def bad(msg):
    FAIL.append(msg)
    print('  ✗ %s' % msg)


def ok(msg):
    print('  ✓ %s' % msg)


def load(pkg, rel):
    p = os.path.join(ROOT, 'ops', 'radius', pkg, rel)
    if not os.path.exists(p):
        bad('缺文件 %s/%s' % (pkg, rel))
        return None
    with io.open(p, encoding='utf-8', newline='') as f:
        return f.read()


def hdr(t):
    print('\n' + '=' * 96)
    print(t)


def main():
    hdr('① 4 文件口径（体积 / CRLF / md5）')
    raw = {}
    tot = 0
    for rel in FILES:
        t = load(PKG, rel)
        if t is None:
            continue
        raw[rel] = t
        b = t.encode('utf-8')
        tot += len(b)
        crlf = t.count('\r\n')
        cr = t.count('\r')
        if crlf or cr:
            bad('%s CRLF=%d 裸CR=%d' % (rel, crlf, cr))
        else:
            ok('%-30s %7d B  md5 %s  CRLF=0' % (rel, len(b), hashlib.md5(b).hexdigest()))
    ok('4 文件合计 %d B < 390000（余 %d）' % (tot, 390000 - tot)) if tot < 390000 \
        else bad('4 文件合计 %d B 越 390000' % tot)

    k = raw[KERNEL]
    kb = load(BASE, KERNEL)
    kl = k.split('\n')
    kbl = kb.split('\n')

    hdr('② workspace / 禁用构造 / noinline / SyncAll')
    host = load(PKG, 'op_host/radius.cpp') or ''
    ws0 = [l for l in host.split('\n') if re.search(r'currentWorkspace\s*\[0\]\s*=\s*0', l)]
    if len(ws0) == 1:
        ok('workspace: `%s`（1 处，严格 0）' % ws0[0].strip())
    else:
        bad('workspace 严格 0 的赋值命中 %d 处' % len(ws0))
    if 'GetWorkspaceSizes(1)' not in host:
        bad('host 未调 GetWorkspaceSizes(1)')

    for tok in BANNED:
        n_new = k.count(tok)
        n_old = kb.count(tok)
        if n_new == n_old:
            note = ''
            if n_new:
                hit = [i + 1 for i, l in enumerate(kl) if tok in l]
                cm = all(kl[i - 1].lstrip().startswith('//') for i in hit)
                note = '（行 %r，全在注释里: %s）' % (hit, cm)
            ok('禁用构造 %-18s %d 处 == 基线%s' % (tok, n_new, note))
        else:
            bad('禁用构造 %-18s 本包 %d != 基线 %d' % (tok, n_new, n_old))
    pat = re.compile(r'\(float\)\s*\(\s*(unsigned|uint\d+_t)\b')
    nf = len(pat.findall(k))
    ok('(float)(unsigned…) 0 处') if nf == 0 else bad('(float)(unsigned…) %d 处' % nf)

    ni_new = len(re.findall(r'__attribute__\(\(noinline\)\)', k))
    ni_old = len(re.findall(r'__attribute__\(\(noinline\)\)', kb))
    if ni_new == ni_old:
        ok('noinline 计数 %d == 基线 %d（Δ0）' % (ni_new, ni_old))
        for i, l in enumerate(kl):
            if '__attribute__((noinline))' in l:
                print('     L%-5d %s' % (i + 1, l.strip()[:88]))
    else:
        bad('noinline 计数 %d != 基线 %d' % (ni_new, ni_old))

    sa_new = [i + 1 for i, l in enumerate(kl) if 'SyncAll' in l]
    sa_old = [i + 1 for i, l in enumerate(kbl) if 'SyncAll' in l]
    print('  SyncAll 出现行: 本包 %r / 基线 %r' % (sa_new, sa_old))
    if len(sa_new) == len(sa_old):
        ok('SyncAll 数量与基线一致（%d 处）' % len(sa_new))
        for i in sa_new:
            print('     L%-5d %s' % (i, kl[i - 1].strip()[:96]))
            print('            缩进=%d' % (len(kl[i - 1]) - len(kl[i - 1].lstrip())))
    else:
        bad('SyncAll 数量 %d != 基线 %d' % (len(sa_new), len(sa_old)))

    hdr('③ 与基线 %s 的精确 diff（行 / 字节 / hunk）' % BASE)
    sm = difflib.SequenceMatcher(None, kbl, kl, autojunk=False)
    ops = [o for o in sm.get_opcodes() if o[0] != 'equal']
    nl = 0
    nl_add = 0
    nl_del = 0
    for tag, i1, i2, j1, j2 in ops:
        nl_add += j2 - j1
        nl_del += i2 - i1
        print('  %-8s 基线 L%d..%d (%d 行) -> 本包 L%d..%d (%d 行)' %
              (tag, i1 + 1, i2, i2 - i1, j1 + 1, j2, j2 - j1))
    nl = nl_add - nl_del
    print('  合计: 删 %d 行 / 增 %d 行 / 净 %+d 行；字节 %+d B（基线 %d B -> 本包 %d B）' %
          (nl_del, nl_add, nl, len(k.encode('utf-8')) - len(kb.encode('utf-8')),
           len(kb.encode('utf-8')), len(k.encode('utf-8'))))
    # 13 个 hunk = E3(5) + E1(1) + E2(7)，与三份源包各自 hunk 结构一一对应
    grp = {'E3': [], 'E1': [], 'E2': []}
    for o in ops:
        b0 = o[1] + 1
        if b0 < 4000:
            grp['E3'].append(o)
        elif b0 < 5000:
            grp['E1'].append(o)
        else:
            grp['E2'].append(o)
    exp = {'E3': 5, 'E1': 1, 'E2': 7}
    for g in ('E3', 'E1', 'E2'):
        n = len(grp[g])
        nb_ = sum(o[4] - o[3] for o in grp[g])
        nd = sum(o[2] - o[1] for o in grp[g])
        if n == exp[g]:
            ok('%s 组 hunk %d 个（删 %d 增 %d 净 %+d），与源包 hunk 结构一致' %
               (g, n, nd, nb_, nb_ - nd))
        else:
            bad('%s 组 hunk %d 个，期望 %d' % (g, n, exp[g]))
    if len(ops) == sum(exp.values()):
        ok('hunk 总数 %d = 5+1+7，无夹带改动' % len(ops))
    else:
        bad('hunk 总数 %d，期望 13' % len(ops))
    for g in ('E3', 'E1', 'E2'):
        for tag, i1, i2, j1, j2 in grp[g]:
            print('    %s 基线 L%d..%d -> 本包 L%d..%d  |  %s' %
                  (g, i1 + 1, i2, j1 + 1, j2, kbl[i1].strip()[:66] if i1 < len(kbl) else ''))

    hdr('④ 三项改动落地自检（逐字锚点）')
    need = [
        ('E1 c3 `as` 还原闸', '? (int32_t)((al + 255u) & ~255u)'),
        ('E1 其余格保 as=al', ': ((al > 0u) ? (int32_t)al : 256);'),
        ('E2 qTailB 三道门', 'const bool qTailB = (!kW) && (nb >= 2)'),
        ('E2 批级哨兵预填', 'Duplicate(u.hits.template ReinterpretCast<float>(), -1.0f, (uint32_t)w);'),
        ('E2 槽切片 gather', 'GatherMask(u.hits[(uint32_t)(tq * as)],'),
        ('E2 槽切片消费', 'LocalTensor<int32_t> hsl = u.hits[(uint32_t)(qTailB ? (tq * as) : 0)];'),
        ('E2 整批一次 V→S', 'PipeBarrier<PIPE_ALL>();   // 整批**一次** V→S'),
        ('E3 T2 阶梯', 'if (alN >= 1024u) {'),
        ('E3 T3 阶梯', 'if (alN >= 2048u) {'),
        ('E3 零重扫起点', 'const int32_t nm0 = (int32_t)(low[lb] >> 16);'),
        ('E3 前缀不推翻', 'Duplicate(rowI[rof + (uint32_t)h0], (int32_t)-1, (uint32_t)(kpad - h0));'),
        ('E3 尾扫接续', 'for (int32_t u0 = nm0; u0 < nu && h < kk32; u0 += 4) {'),
    ]
    for name, s in need:
        if k.count(s) == 1:
            ok('%-18s 1 处' % name)
        else:
            bad('%-18s 命中 %d 处' % (name, k.count(s)))

    hdr('⑤ 新增槽位的 32 B 对齐穷举（红线 ⑫/§4-1）')
    viol = 0
    cases = 0
    for pcap in (2048, 4096):
        for al in range(64, pcap + 1, 64):
            for d2f16 in (0, 1):
                asl = ((al + 255) & ~255) if d2f16 else al
                if asl < 1:
                    continue
                tb = pcap // asl
                if tb < 1:
                    viol += 1
                    print('  ✗ pcap=%d al=%d as=%d => TbB=0' % (pcap, al, asl))
                    continue
                for nb in range(2, min(tb, 16) + 1):
                    cases += 1
                    if (asl % 64) != 0:
                        viol += 1
                        print('  ✗ as=%d 非 64 lane 倍数' % asl)
                    if (4 * asl) % 32 != 0:
                        viol += 1
                        print('  ✗ 槽基址步长 %d B 非 32 B' % (4 * asl))
                    if ((nb * asl) % 8) != 0:
                        viol += 1
                        print('  ✗ 哨兵铺底 %d lane 非 32 B' % (nb * asl))
                    if nb * asl > pcap:
                        viol += 1
                        print('  ✗ w=%d > pcap=%d' % (nb * asl, pcap))
                    if (nb - 1) * asl + al > pcap:
                        viol += 1
                        print('  ✗ 末槽越界 %d > pcap=%d' % ((nb - 1) * asl + al, pcap))
    print('  穷举 pcap in {2048,4096} x al%%64==0 x {as=al, as=ceil256(al)} x nb=2..min(TbB,16)：'
          '%d 组合法组，违约 %d' % (cases, viol))
    if viol == 0:
        ok('槽基址 tq*as*4 恒 256 B 对齐；w=nb*as 恒整 32 B；末槽 (nb-1)*as+al ≤ pcap；nhb[16] 界安全')
    else:
        bad('对齐/越界违约 %d 处' % viol)

    hdr('⑥ 结论')
    if FAIL:
        print('RESULT: FAIL  (%d 项失败)' % len(FAIL))
        for f in FAIL:
            print('   - %s' % f)
        return 1
    print('RESULT: PASS   (静态红线：0 项失败)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
