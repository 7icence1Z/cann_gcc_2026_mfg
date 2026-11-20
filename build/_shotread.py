# -*- coding: utf-8 -*-
"""读数秒级解析器（只读，不改任何台账）。

用法:
    python build/_shotread.py 6afc886d            # 8 位前缀即可
    python build/_shotread.py 6afc886d6bd0f9be371079cb

输出:
    ① 三要素（用例 1 / 用例 2 / 状态）
    ② 1/160 网格自检 + 两个世界的 matched
    ③ 与分母无关的 f/g 上下界（p <= f <= 2p）
    ④ 同族历史读数分布（按变体名前缀聚类），用来判断"落在族内还是族外"
    ⑤ 与上一炮的对照行
"""
import io
import json
import re
import sys

CACHE = 'build/shots_cache.json'
LOG = 'build/shotlog.tsv'


def lattice(p, tip=''):
    out = []
    for D in (160, 320, 480, 640):
        x = p * D
        if abs(x - round(x)) < 1e-6:
            out.append('p*%d = %d' % (D, round(x)))
    return out


def family(name):
    """变体名 -> 族标签（窗语义）。"""
    n = name.split('-')[0]
    if 'suffix' in name:
        return '后缀窗'
    if 'fullscan' in name or 'full' in name:
        return '全量窗'
    if 'closed' in name or 'faithful' in name:
        return '闭窗'
    return None


def main():
    key = sys.argv[1]
    d = json.load(io.open(CACHE, encoding='utf-8'))
    hit = [k for k in d if k.startswith(key)]
    if len(hit) != 1:
        print('sid 前缀匹配到 %d 条：%s' % (len(hit), hit[:5]))
        if not hit:
            return 1
    k = hit[0]
    e = d[k]
    c = e['cases']
    print('sid   %s' % k)
    print('状态  %s' % e.get('status'))
    print('拉取  %s' % e.get('fetched'))
    c1, c2 = c[0], c[1]
    print('用例1 %-14s prec=%s  time=%s us' % (c1['status'], c1['prec'], c1['time_us']))
    print('用例2 %-14s prec=%s  time=%s us' % (c2['status'], c2['prec'], c2['time_us']))
    print('用例3-8 ' + ', '.join('%s' % x['status'] for x in c[2:]))

    p = c2['prec']
    if p and p != 1.0:
        print('\n[1/160 网格] ' + '  '.join(lattice(p)))
        print('[世界 A: D=320 E=160] matched = %d' % round(p * 320))
        print('[世界 B: D=160 E=80 ] matched = %d' % round(p * 160))
        lo, hi = p, min(1.0, 2 * p)
        print('[硬不等式 p <= f <= 2p]  f ∈ [%.3f, %.3f]   g ∈ [0.000, %.3f]' % (lo, hi, p))

    # 同族历史读数
    rows = [l for l in io.open(LOG, encoding='utf-8', newline='').read().split('\n') if l and not l.startswith('#')]
    print('\n[同族历史读数]')
    fams = {}
    for r in rows:
        col = r.split('\t')
        if len(col) < 6:
            continue
        m = re.search(r'prec=([0-9.]+)', col[4])
        if not m:
            continue
        v = float(m.group(1))
        if v == 1.0:
            continue
        f = family(col[1])
        if f:
            fams.setdefault(f, []).append((v, col[1], col[0]))
    for f, lst in sorted(fams.items()):
        vals = sorted(x[0] for x in lst)
        print('  %-6s n=%-3d min=%.4f p25=%.4f 中位=%.4f p75=%.4f max=%.4f'
              % (f, len(vals), vals[0], vals[len(vals) // 4], vals[len(vals) // 2],
                 vals[3 * len(vals) // 4], vals[-1]))
    if p and p != 1.0:
        for f, lst in sorted(fams.items()):
            vals = sorted(x[0] for x in lst)
            pos = sum(1 for v in vals if v < p)
            print('  本炮 p=%.4f 在 %s 族里超过 %d/%d 条' % (p, f, pos, len(vals)))

    print('\n[最近 3 炮]')
    for r in rows[-3:]:
        print('  ' + r)
    return 0


if __name__ == '__main__':
    sys.exit(main())
