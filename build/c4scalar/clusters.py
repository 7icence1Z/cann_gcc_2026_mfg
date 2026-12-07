import io, re

def agg_rows(path):
    agg = {}
    for ln in io.open(path, encoding='utf-8'):
        m = re.match(r'^D:/[^:]+:(\d+)\s+(\d+)\s+([\d.]+)/query\s*$', ln.strip())
        if m:
            agg[int(m.group(1))] = agg.get(int(m.group(1)), 0) + int(m.group(2))
    return agg

inst = agg_rows(r'build\c4scalar\SITE_v2523.txt')
clean = agg_rows(r'build\c4scalar\SITE_v2523_clean.txt')
q = 7585.0
PRICE = 7.4
CLOCK = 1814.0
BODY = 424.223 * CLOCK / (q / 40.0)
INST_TOT = 4217602

art = {l: c for l, c in inst.items() if 1236 <= l <= 1262}
art_sum = sum(art.values())
clean_sum = sum(clean.values())
print('inst lines=%d Σ=%d ; clean lines=%d Σ=%d' % (len(inst), sum(inst.values()), len(clean), clean_sum))
print('artifact(lines1241/1245/etc) Σ=%d = %.2f/query = %.1f%% of inst' % (
    art_sum, art_sum / q, art_sum / INST_TOT * 100))
print('top artifact lines:', sorted(art.items(), key=lambda kv: -kv[1])[:8])
print('未归属 = %d - %d - %d = %d' % (INST_TOT, art_sum, clean_sum, INST_TOT - art_sum - clean_sum))
print('真标量 = %d = %.2f/query ; %.1f cycle/query = %.2f%% of body(%.0f) = %.1f us of 424.223' % (
    clean_sum, clean_sum / q, clean_sum / q * PRICE, clean_sum / q * PRICE / BODY * 100, BODY,
    clean_sum / q * PRICE / CLOCK))
print()
groups = [('阶段2 点直方图', [4563, 4564]), ('阶段2 查询直方图', [4582, 4583]),
          ('阶段4 点散射', [4805, 4808, 4836, 4848]), ('阶段4 查询散射', [4870, 4873, 4878, 4884]),
          ('校准 RadiusSortCalib', [3893, 3898, 3913, 3914])]
used, cs = set(), 0
print('%-24s %8s %8s %8s %8s %7s' % ('cluster', 'acc', '/query', 'cyc/q', 'us/case', '%body'))
for name, ls in groups:
    a = sum(clean.get(l, 0) for l in ls)
    used |= set(ls)
    cs += a
    print('%-24s %8d %8.2f %8.1f %8.2f %6.2f%%' % (name, a, a / q, a / q * PRICE,
                                                   a / q * PRICE / CLOCK, a / q * PRICE / BODY * 100))
rest = clean_sum - cs
print('%-24s %8d %8.2f %8.1f %8.2f %6.2f%%' % ('其余 %d 行' % len(set(clean) - used), rest, rest / q,
                                               rest / q * PRICE, rest / q * PRICE / CLOCK,
                                               rest / q * PRICE / BODY * 100))
print('%-24s %8d %8.2f %8.1f %8.2f %6.2f%%' % ('Σ 真标量', clean_sum, clean_sum / q,
                                               clean_sum / q * PRICE, clean_sum / q * PRICE / CLOCK,
                                               clean_sum / q * PRICE / BODY * 100))
print()
for frac, tag in ((1.0, '全部'), (0.56, '点簇(56%)'), (0.15, '唯一可删(15%)')):
    d = clean_sum / q * PRICE * frac
    print('删 %-14s => -%.1f cycle/query = -%.2f%% body = -%.1f us => c4 %.1f us' % (
        tag, d, d / BODY * 100, d / BODY * 424.223, 424.223 - d / BODY * 424.223))
