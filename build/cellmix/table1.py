# -*- coding: utf-8 -*-
"""cellmix 第六步：输出 §1 表格数据（逐格 top3，含 evidence 行号）。只读。"""
import io, json, math, os, sys
sys.stdout.reconfigure(encoding='utf-8')
OUT = r'D:\cann_gcc_2026_mfg\build\cellmix'
rows = json.load(io.open(os.path.join(OUT, 'shots_full3.json'), encoding='utf-8'))
LN15 = math.log(1.5)
TB = [5.313, 4.603, 35.377, 99.879, 72.102, 58.321, 5.647, 4.660]

def sc(t, i):
    return 100.0 / (1.0 + math.log(t / TB[i]) / LN15)

for ci in range(8):
    print('\n### c%d' % (ci + 1))
    cand = [(r['t'][ci], r) for r in rows if r['t'][ci]]
    cand.sort(key=lambda x: x[0])
    # 只取前 3 名（但同名变体/同字节重复要标出来）
    for k, (t, r) in enumerate(cand[:4], 1):
        print('  %d) %9.3f  %-22s %s  8/8=%s prec=%s  shotlog L%d  cache L%d  md5=%s  score=%.2f'
              % (k, t, r['var'], r['ts'][:16], 'Y' if r['allpass'] else 'N', r['prec'][ci],
                 r['line'], r['cacheline'] or 0, (r['md5'] or '-')[:8], sc(t, ci)))
