"""audit218 —— Q6 用：从缓存里只读地取 47 条用例 2 读数，算"巧合"的期望重数。

不读 build/shotlog.tsv（那是权威表，但 tools/shots.py 会重写它，绝不碰），
只读 build/shots_cache.json（判题 API 回填的原始缓存，只读打开）。
"""
import json
import os
from collections import Counter
from itertools import combinations
from fractions import Fraction

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
CACHE = os.path.join(ROOT, 'build', 'shots_cache.json')


def main():
    with open(CACHE, 'r', encoding='utf-8') as fh:
        cache = json.load(fh)
    vals = []
    for sid, rec in cache.items():
        cases = rec.get('cases') or rec.get('case') or []
        if isinstance(cases, dict):
            cases = [cases[k] for k in sorted(cases, key=lambda s: int(''.join(
                c for c in s if c.isdigit()) or 0))]
        if len(cases) < 2:
            continue
        c2 = cases[1]
        prec = c2.get('prec')
        if prec is None:
            continue
        vals.append((float(prec), sid))

    print(f'用例 2 读数条数 = {len(vals)}')
    on_grid = [v for v, _ in vals if abs(v * 160 - round(v * 160)) < 1e-9]
    print(f'落在 1/160 网格上 = {len(on_grid)}/{len(vals)}')
    ints = sorted({round(v * 160) for v in on_grid})
    print(f'不同网格点 = {len(ints)} 个，取值 = {[f"{i}/160" for i in ints]}')

    print('\n--- 巧合 1：两条读数相加恰为 1.0（= 160/160）---')
    pairs = [(a, b, sa, sb) for (a, sa), (b, sb) in combinations(vals, 2)
             if abs(a + b - 1.0) < 1e-12]
    print(f'  实测对数 = {len(pairs)}')
    for a, b, sa, sb in pairs:
        print(f'    {a:.5f} + {b:.5f} = 1.0    ({sa[:8]} , {sb[:8]})')
    n = len(vals)
    tot_pairs = n * (n - 1) // 2
    # 网格上随机取值的期望：a+b=160 只有一种和，分母约 320 个可能和
    print(f'  全部对数 = {tot_pairs}，若读数均匀落在 1/160 网格上，'
          f'某个指定和值的期望对数 ≈ {tot_pairs}/320 ≈ {tot_pairs/320.0:.2f}')
    print('  => 出现 1~3 对"加起来等于 1.0"是**预期之内**，不是信息。')

    print('\n--- 巧合 2：两条读数相差恰为 1/80（= 2/160）---')
    d = [(a, b) for (a, _), (b, _) in combinations(vals, 2) if abs(abs(a - b) - 1.0 / 80) < 1e-12]
    print(f'  实测对数 = {len(d)}，期望 ≈ {tot_pairs/320.0:.2f}')

    print('\n--- 巧合 3：读数落在 1/40 网格上（"看起来圆"，如 0.425）---')
    q = [(v, s) for v, s in vals if abs(v * 40 - round(v * 40)) < 1e-9]
    print(f'  实测条数 = {len(q)}/{len(vals)}，期望 ≈ {len(vals)/4.0:.1f}')
    print(f'  取值 = {sorted({f"{v:.5f}" for v, _ in q})}')

    print('\n--- 巧合 4：0.7125 的整数分解 ---')
    v = Fraction(0.7125).limit_denominator(100000)
    print(f'  0.7125 = {v} = {v.numerator}/{v.denominator}；×160 = {float(v)*160:g}；'
          f'×320 = {float(v)*320:g}')
    for k in (2, 4, 8, 16, 32, 64):
        print(f'    /{k:3d} = {float(v)/k:.10f}   ×{k:3d} = {float(v)*k:g}')

    print('\n--- 巧合 5：与 v169 (=0.50625) 的差 ---')
    print(f'  0.7125 - 0.50625 = {0.7125 - 0.50625:g} = {(0.7125-0.50625)*160:g}/160')
    print('  这个差 = r 的两倍增量 / 2E，是模型内恒等式，不是巧合。')

    print('\n--- 巧合 6：相邻读数（排序后的空隙）---')
    s = sorted(set(on_grid))
    gaps = Counter(f'{round((b-a)*160)}/160' for a, b in zip(s, s[1:]))
    print(f'  相邻网格空隙分布 = {dict(gaps)}')


if __name__ == '__main__':
    main()
