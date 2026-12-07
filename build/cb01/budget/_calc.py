import io

f = 1.803e9
C = 40
IDEAL = 0.094  # cycle / pair, BRIEF §4

cells = ['c1', 'c2', 'c3', 'c4', 'c5', 'c6', 'c7', 'c8']
tbest = [5.130, 4.527, 32.367, 85.356, 67.390, 38.860, 5.197, 4.660]
m = [75, 20, 1216, 25777, 5092, 51663, 75, 20]
nlo = [448, 448, 16385, 16385, 57345, 4097, 448, 448]
nhi = [448, 448, 20480, 20480, 61440, 8192, 448, 8192]
k = [32, 32, 64, 64, 64, 32, 32, 32]
bd = [20, 20, 40, 40, 40, 40, 20, 20]
# v438 actually-scanned (query,block) pairs -> points
P = [123, 0, 2585, 7.3e4, 5.3e4, 3.2e4, 97, 9]
NB = [512, 512, 2048, 2048, 2048, 512, 2048, 512]
cur = [8.850, 7.240, 69.754, 584.988, 266.638, 385.774, 8.983, 7.297]

rows = []
for i, c in enumerate(cells):
    cyc = tbest[i] * 1e-6 * f * C
    mn_lo = m[i] * nlo[i]
    mn_hi = m[i] * nhi[i]
    bud_hi = cyc / mn_lo      # best case budget (small n)
    bud_lo = cyc / mn_hi      # worst case budget (big n)
    ideal_lo = mn_lo * IDEAL / (f * C) * 1e6   # us
    ideal_hi = mn_hi * IDEAL / (f * C) * 1e6
    outB = m[i] * k[i] * 16
    bwr = outB / (tbest[i] * 1e-6)
    scan = P[i] * NB[i]
    bud_scan = cyc / scan if scan else 0
    rows.append((c, m[i], '%d-%d' % (nlo[i], nhi[i]), k[i], bd[i],
                 '%.3g' % mn_lo if mn_lo == mn_hi else '%.3g-%.3g' % (mn_lo, mn_hi),
                 '%.4g' % bud_hi if mn_lo == mn_hi else '%.4g-%.4g' % (bud_hi, bud_lo),
                 '%.2f-%.2f' % (min(ideal_lo, ideal_hi), max(ideal_lo, ideal_hi)),
                 '%.2f' % (tbest[i] / ideal_hi) + '-' + '%.2f' % (tbest[i] / ideal_lo),
                 '%.3g' % outB,
                 '%.0f%%' % (100 * bwr / 400e9) + '/' + '%.0f%%' % (100 * bwr / 800e9),
                 '%.3g' % scan, '%.3g' % bud_scan,
                 '%.2f' % (cur[i] / tbest[i])))

hdr = ['cell', 'm', 'n', 'k', 'B', 'm*n', 'cycle/pair(tbest)', 'bruteforce_us',
       'tbest/brute', 'outB', 'bw%%@400/800', 'scan_pairs', 'cyc/scan_pair', 't/tbest']
lines = ['\t'.join(hdr)]
for r in rows:
    lines.append('\t'.join(str(x) for x in r))

# extra: output-bandwidth cap on m*k
lines.append('')
lines.append('m*k cap from write bw (m*k <= BW*tbest/16):')
for i, c in enumerate(cells):
    cap400 = 400e9 * tbest[i] * 1e-6 / 16
    cap800 = 800e9 * tbest[i] * 1e-6 / 16
    lines.append('%s cap400=%.3g (k<=%.1f if m=%d)  cap800=%.3g (k<=%.1f)' %
                 (c, cap400, cap400 / m[i], m[i], cap800, cap800 / m[i]))

# extra: 8-core-equivalent / per-query numbers
lines.append('')
lines.append('per-core queries & per-query budget:')
for i, c in enumerate(cells):
    qpc = m[i] / bd[i]
    lines.append('%s m/B=%.2f -> ceil=%.0f ; tbest per core = %.2f us ; per query = %.1f ns = %.0f cyc'
                 % (c, qpc, -(-m[i] // bd[i]), tbest[i], tbest[i] * 1000 / (-(-m[i] // bd[i])),
                    tbest[i] * 1e-6 * f / (-(-m[i] // bd[i]))))

io.open('build/cb01/budget/_calc.txt', 'w', encoding='utf-8', newline='\n').write('\n'.join(lines))
print('ok')
