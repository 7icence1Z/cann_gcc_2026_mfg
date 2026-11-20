import io, json, math

d = json.load(io.open('build/shots_cache.json', encoding='utf-8'))
TB = [7.086666666666667, 5.35, 53.861, 493.74283333333335, 205.28066666666666,
      145.17333333333335, 7.1066666666666665, 5.176666666666667]
rows = []
for line in io.open('build/shotlog.tsv', encoding='utf-8', newline=''):
    p = line.rstrip('\n').split('\t')
    if len(p) > 2:
        rows.append(p)
by_sid = {p[2]: p for p in rows}

want = ['v320-spincal', 'v321-row0poison', 'v322-unprobe', 'v323-batchfirst', 'v324-nospin']
for v in want:
    row = [p for p in rows if p[1] == v]
    if not row:
        print(v, 'NOT IN LEDGER')
        continue
    row = row[-1]
    sid = row[2]
    c = d[sid]['cases']
    t = [x['time_us'] for x in c]
    pr = [x['prec'] for x in c]
    print('%s  %s  sid=%s' % (row[0], v, sid))
    print('   prec ', ' '.join('%.6g' % p for p in pr))
    print('   time ', ' '.join(('%9.3f' % x) if x else '     None' for x in t))
    if all(abs(p - 1.0) < 1e-12 for p in pr):
        sc = [100.0 / (1.0 + math.log(max(t[i], 1e-9) / TB[i]) / math.log(1.5)) for i in range(8)]
        print('   逐格分', ' '.join('%.2f' % s for s in sc), ' 均分 %.3f' % (sum(sc) / 8.0))
        print('   倍数  ', ' '.join('%.2fx' % (t[i] / TB[i]) for i in range(8)))
    print('')

print('tbest  ', ' '.join('%9.3f' % x for x in TB))
