# -*- coding: utf-8 -*-
import io, sys
sys.stdout.reconfigure(encoding='utf-8')
p = 'build/v2117_verify.py'
t = io.open(p, encoding='utf-8', newline='').read()

if '--pkg=' not in t:
    t = t.replace("PKG = 'v2117-c4-2x-stage3'",
                  "_pv = [a.split('=', 1)[1] for a in sys.argv[1:] if a.startswith('--pkg=')]\n"
                  "PKG = _pv[0] if _pv else 'v2117-c4-2x-stage3'")
    t = t.replace("    ('c4-dense-r20',  20480,  8192, 2, 64, 2.0000, 0, 0, 0, 0, 1, 0, 0, 0),",
                  "    ('c4-dense-r20',  20480,  8192, 2, 64, 2.0000, 0, 0, 0, 0, 1, 0, 0, 0, 1),")
    for _n in ("('c4-k64',        20480, 22272", "('c4-sparse-r01', 16384, 16384",
               "('c4-same-ign',   16384, 16384", "('c4-k32',        16384,  8192",
               "('c4-hot',        16384,  8192", "('c4-m81920',     20480, 81920"):
        i = t.index(_n)
        j = t.index('),', i)
        t = t[:j] + ', 0),' + t[j + 2:]

i0 = t.index('    # 逐用例解：A==B / ok / nqsum / unw / viol / aln')
i1 = t.index('def main():')
NEW = '''    # 逐用例解：只认「用例行」（带 n= 与 k= 的那一行），避免把汇总行/列行混进来
    row = {}
    for cn in [c[0] for c in cs]:
        m = re.search(r'^.*?\\b' + re.escape(cn) + r'\\b.*?A==B:\\s*(\\w+)\\s+ok=(\\d+)/(\\d+)\\s+'
                      r'nqsum=(\\d+)/(\\d+)\\s+unw=(\\d+)/(\\d+).*?viol=(\\d+)', out, re.M)
        if m:
            row[cn] = dict(ab=m.group(1), ok=int(m.group(2)), okn=int(m.group(3)),
                           nq=m.group(4), nqn=m.group(5), unw=m.group(6), unwid=m.group(7),
                           viol=m.group(8))
    fb = {c[0]: (c[14] if len(c) > 14 else 0) for c in cs}
    for cn, d in row.items():
        print('-- %-14s A==B=%-5s ok=%d/%d  nqsum=%s/%s  unw=%s/%s  viol=%s  %s'
              % (cn, d['ab'], d['ok'], d['okn'], d['nq'], d['nqn'], d['unw'], d['unwid'], d['viol'],
                 '（预期回退臂）' if fb.get(cn) else ''))
    if len(row) < len(cs):
        bad('用例行只解出 %d/%d 例' % (len(row), len(cs)))
    nab = [cn for cn, d in row.items() if d['ab'] != 'True']
    bad('A!=B: ' + ','.join(nab)) if nab else ok('A==B 逐字节相同 %d/%d 例' % (len(row), len(cs)))
    nqo = [cn for cn, d in row.items() if d['nq'] != d['nqn']]
    bad('Σnq != m: ' + ','.join(nqo)) if nqo else ok('Σnq == m 全部 %d 例' % len(row))
    nw = [cn for cn, d in row.items() if d['unw'] != '0']
    bad('unwritten != 0: ' + ','.join(nw)) if nw else ok('unwritten == 0 全部 %d 例' % len(row))
    nv = [cn for cn, d in row.items() if d['viol'] != '0']
    bad('violation != 0: ' + ','.join(nv)) if nv else ok('契约 violation == 0 全部 %d 例' % len(row))
    nk = [cn for cn, d in row.items() if d['ok'] != d['okn'] and not fb.get(cn)]
    if nk:
        bad('每核 ok 未满: ' + ','.join('%s=%d/%d' % (cn, row[cn]['ok'], row[cn]['okn']) for cn in nk))
    else:
        ok('每核 ok 满: ' + ','.join('%s=%d/%d' % (cn, row[cn]['ok'], row[cn]['okn']) for cn in row))
    nf = [cn for cn in row if fb.get(cn) and row[cn]['ok'] != 0]
    if nf:
        print('        （注：%s 标了 fb=1 却 ok!=0，说明该例本次真的进了 CSR 臂）' % ','.join(nf))
    aln = re.findall(r'aln=(\\d+)/bad=(\\d+)', out)
    if aln and all(b == '0' for a, b in aln):
        ok('GM DMA 基址 32 B 对齐 aln=%s / bad=0' % ','.join(a for a, b in aln))
    elif aln:
        bad('GM DMA 基址对齐 bad != 0：%s' % ','.join('%s/%s' % t2 for t2 in aln))
    else:
        bad('没有 aln/bad 读数')


'''
t = t[:i0] + NEW + t[i1:]
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('ab40 verdict block rewritten; file %d B' % len(t.encode('utf-8')))
