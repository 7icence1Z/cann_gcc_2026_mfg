"""把 casediff 的 17 条 `B>1` 真实用例做一次"算术闭合"（零炮）。

casediff 只报"差了多少元素"，不报语义。三把尺子的差元素数恰好由三个量决定：

    diff(v207) = F + 2Z                （命中槽：row0 改 1；空槽：两行都改）
    diff(v208) = 2F - F0 + 2Z          （命中槽 row0 改 1 + row1 在 xb != 0 时改 1）
    diff(v209) = F                     （命中槽只改 row1）

    F = 命中槽数，Z = E - F = 空槽数，F0 = 扫描起点 xb == 0 的命中槽数，E = m*K

⇒ 可以**只用三个差元素数**反解出 (F, Z, F0)，再与用例自己声明的 shape 对账：

    (diff207 + diff209) / 2 == m*K     ← 左边来自三个模型的代数，右边来自 py[-1]*K

这是"模型 ↔ 真实 kernel"之间一条与 numpy 参照无关的独立闭合式：`m` 从 `py[-1]` 读、
`K` 从 hostsim 的 `multi` 语料读（`K=4`），两边没有任何共享输入。
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TXT = os.path.join(ROOT, 'build', 'shapemeter', '_casediff_v2xx_rulers.txt')

LINE = re.compile(r'^\s+#(\d+)\s+multi\s+B=(\d+)\s+px=\[([^\]]*)\]\s+py=\[([^\]]*)\]\s+'
                  r'bn=\[([^\]]*)\]\s+差元素 \{([^}]*)\}')


def main():
    blocks = {}
    cur = None
    for ln in open(TXT, encoding='utf-8'):
        m = re.match(r'^对比 (\S+)  vs  (\S+)', ln)
        if m:
            cur = m.group(1)
            blocks[cur] = {}
            continue
        m = LINE.match(ln)
        if m and cur:
            did = int(m.group(1))
            py = [int(v) for v in m.group(4).split(',')]
            diffs = {}
            for part in m.group(6).split(','):
                k, v = part.split(':')
                diffs[int(k)] = int(v)
            blocks[cur][did] = dict(bx=int(m.group(2)),
                                    px=[int(v) for v in m.group(3).split(',')],
                                    py=py, diffs=diffs)
        if '未变' in ln and cur:
            m2 = re.match(r'^\s+#(\d+)\s+multi.*px=\[([^\]]*)\]\s+py=\[([^\]]*)\]', ln)
            if m2:
                did = int(m2.group(1))
                blocks[cur][did] = dict(bx=len(m2.group(2).split(',')) - 1,
                                        px=[int(v) for v in m2.group(2).split(',')],
                                        py=[int(v) for v in m2.group(3).split(',')],
                                        diffs={0: 0})

    packs = list(blocks)
    print('读到 %d 个对比块：%s' % (len(packs), ', '.join(packs)))
    ids = sorted(set().union(*[set(b) for b in blocks.values()]))
    print('B>1 用例 %d 条（+ 未变条目也记进来）：%s' % (len(ids), ids))
    K = 4
    print()
    print('  #case  m   bx  by   E=mK | diff207 diff208 diff209 | F    Z    F0  | (d207+d209)/2 | 闭合')
    okc = 0
    rows = []
    for did in ids:
        d207 = blocks['v207-jmeter'][did]['diffs']
        d208 = blocks['v208-jmeter-local'][did]['diffs']
        base = blocks['v207-jmeter'][did]
        m = base['py'][-1]
        by = len(base['py']) - 1
        bx = len(base['px']) - 1
        E = m * K
        # 取 bn 里最大的那个（语义差与 bn 无关；未变条目只有 0）
        v207 = max(d207.values())
        v208 = max(blocks['v208-jmeter-local'][did]['diffs'].values())
        v209 = max(blocks['v209-row0probe'][did]['diffs'].values()) if did in blocks['v209-row0probe'] else 0
        F = v209
        Z = (v207 - v209) / 2.0
        F0 = 2 * F + 2 * Z - v208
        calc = (v207 + v209) / 2.0
        good = (abs(calc - E) < 1e-9 and Z >= 0 and F <= E and F0 >= 0 and F0 <= F)
        okc += 1 if good else 0
        rows.append((did, m, bx, by, E, v207, v208, v209, F, Z, F0, good))
        print('  #%-4d %3d %3d %3d %6d | %7d %7d %7d | %4d %4.0f %4.0f | %13.1f | %s'
              % (did, m, bx, by, E, v207, v208, v209, F, Z, F0, calc, 'OK' if good else 'FAIL'))
    print()
    print('闭合 %d / %d 条（`(diff207+diff209)/2 == m*K` 且 Z、F0 在合法区间）' % (okc, len(ids)))
    print()
    print('把每条用例也当一次读数（p = 1 - diff/(2E)）：')
    print('  #case  p(v207,row1全局)  p(v208,row1局部)  p(v209,row0全局)')
    for r in rows:
        did, m, bx, by, E, v207, v208, v209, F, Z, F0, good = r
        print('  #%-4d  %12.6f  %15.6f  %15.6f'
              % (did, 1 - v207 / (2.0 * E), 1 - v208 / (2.0 * E), 1 - v209 / (2.0 * E)))
    print()
    print('注：这些是**我们自己的语料**（dense multi，K=4），比例与判题机用例 2 不同；')
    print('    它们只用来证明三条代数式在真实 kernel 上闭合，不用来预测任何读数。')
    return 0 if okc == len(ids) else 1


if __name__ == '__main__':
    sys.exit(main())
