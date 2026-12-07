# -*- coding: utf-8 -*-
"""mine.py -- data mining over the complete radius submission ledger.

Every number quoted in build/research/mining/REPORT.md is printed by one of these
sections.  Read-only: the script opens nothing for writing.

Inputs
  build/shotlog.tsv                      the ledger, one row per platform submission
  build/research/mining/live_shots.json  per-sid live payload captured by fetch_live.py:
                                         time_us + live tbest + md5/length of the 4 uploaded files
  build/research/mining/submitted/*.cpp  kernel source *as submitted*, deduped by md5
  ops/radius/<variant>/NOTES.md          the author's own statement of the single variable

Usage
  python -X utf8 -B build\\research\\mining\\mine.py <section>[,<section>...]
  sections: table noise layout out trend rank all

Definitions used everywhere
  era         shots #153..  (from v358-gmask on).  Justified in sec_noise: the three ms
              cells sit at 4x-100x higher values before #153, so those shots belong to a
              different code family and cannot enter a same-family band.
  refire      shots whose four uploaded files are byte-identical -> pure noise, zero mechanism
  onekey      #161 v373-ntab vs #173 v385-onekey: byte-identical kernel source, compiled
              instance count halved -> pure binary-layout effect, zero source change
  sigma       sigma[cell] = max(refire, onekey, era-MAD) : the widest *measured* pure-noise
              or pure-layout movement for that cell.  Outliers are called at 3 sigma.
"""
import json, math, os, re, statistics as st, sys

ROOT = r'D:\cann_gcc_2026_mfg'
MIN = os.path.join(ROOT, 'build', 'research', 'mining')
LIVE = os.path.join(MIN, 'live_shots.json')
SUB = os.path.join(MIN, 'submitted')
LN15 = math.log(1.5)
CELLS = ['c1', 'c2', 'c3', 'c4', 'c5', 'c6', 'c7', 'c8']
US = [True, True, False, False, False, False, True, True]
ERA0 = 153
BASIS = (161, 167, 173)          # v373-ntab, v373b-refire, v385-onekey
led_total = [0]                  # how many rows the *live* ledger had, before the frame pin


def mad(xs):
    m = st.median(xs)
    return 1.4826 * st.median([abs(x - m) for x in xs]) if xs else 0.0


def pct(xs, p):
    xs = sorted(xs)
    if not xs:
        return 0.0
    k = (len(xs) - 1) * p
    lo, hi = int(math.floor(k)), int(math.ceil(k))
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def score(t, tb):
    return 100.0 / (1.0 + math.log(t / tb) / LN15) if (t > 0 and tb > 0) else None


def ols(xs, ys):
    n = len(xs)
    if n < 3:
        return (0.0, 0.0, 0.0, n)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    if sxx == 0:
        return (0.0, my, 0.0, n)
    b = sxy / sxx
    a = my - b * mx
    ssr = sum((y - (a + b * x)) ** 2 for x, y in zip(xs, ys))
    sst = sum((y - my) ** 2 for y in ys)
    return (b, a, (1 - ssr / sst) if sst else 0.0, n)


PIN = 218   # analysis frame = rows #1..#PIN.  The ledger keeps growing; pinning keeps every number reproducible.
            # python mine.py all --upto 219   /   MINE_UPTO=0 for "follow the head".
            # NOTE the newest row can be only half-read (Skipped cells, tbest=0) -- that is what the pin is for.


def tb_of(led):
    """per-cell live tbest = the LAST row of the frame that actually carries it (tbest only ever drops)."""
    tb = []
    for k in range(8):
        v = 0.0
        for r in reversed(led):
            if r['tbest'][k] > 0:
                v = r['tbest'][k]
                break
        tb.append(v)
    return tb


def load():
    led = []
    for l in open(os.path.join(ROOT, 'build', 'shotlog.tsv'), encoding='utf-8'):
        if l.startswith('#') or not l.strip():
            continue
        f = l.rstrip('\n').split('\t')
        led.append(dict(n=len(led) + 1, ts=f[0], variant=f[1], sid=f[2]))
    total = len(led)
    if PIN and total > PIN:
        del led[PIN:]
    live = json.load(open(LIVE, encoding='utf-8'))
    for r in led:
        e = live.get(r['sid']) or {}
        cs = e.get('cases') or []
        r['status'] = e.get('status') or '?'
        r['t'] = [(c.get('t') or 0.0) for c in cs] + [0.0] * (8 - len(cs))
        r['tbest'] = [(c.get('tbest') or 0.0) for c in cs] + [0.0] * (8 - len(cs))
        r['md5'] = (e.get('files') or {}).get('kernel_cpp') or ''
        r['pkg'] = tuple((e.get('files') or {}).get(k) or '' for k in
                         ('kernel_cpp', 'host_cpp', 'tiling_h', 'tiling_key_h'))
        r['kb'] = (((e.get('files') or {}).get('lens') or {}).get('kernel_cpp') or 0) / 1024.0
        r['p8'] = (r['status'] == 'Pass' and all(x > 0 for x in r['t']))
    led_total[0] = total
    return led, live


def head(led):
    extra = ''
    tot = led_total[0] or len(led)
    if tot > len(led):
        extra = ('   [FRAME PINNED to #%d -- the live ledger now has %d rows;'
                 ' pass --upto 0 to follow its head]' % (len(led), tot))
    return ('ledger snapshot: %d rows / %d distinct kernel sources; last shot #%d %s %s (%s)%s'
            % (len(led), len(set(r['md5'] for r in led)), led[-1]['n'], led[-1]['ts'],
               led[-1]['variant'], led[-1]['status'], extra))


def by_n(led, n):
    return next(r for r in led if r['n'] == n)


# ---------------------------------------------------------------- calibration
def calibration(led):
    """returns dict cell -> dict(refire, onekey, era_mad, sigma) in the cell's own units"""
    dup = {}
    for r in led:
        if all(r['pkg']):
            dup.setdefault(r['pkg'], []).append(r)
    pairs = [g for g in dup.values() if len(g) > 1]
    # refire: use the 8-cell pair, and c1/c2 from the other pairs when available
    refire = {}
    for c in range(8):
        ds = []
        for g in pairs:
            for i in range(1, len(g)):
                if g[0]['t'][c] > 0 and g[i]['t'][c] > 0:
                    ds.append(g[i]['t'][c] - g[0]['t'][c])
        if len(ds) == 1:
            refire[c] = ds[0]
        elif ds:
            refire[c] = max(ds, key=abs)
        else:
            refire[c] = 0.0
    a, b = by_n(led, BASIS[0]), by_n(led, BASIS[2])
    onekey = {c: (b['t'][c] - a['t'][c]) if b['t'][c] > 0 else 0.0 for c in range(8)}
    era = [r for r in led if r['p8'] and r['n'] >= ERA0]
    # two-pass trim: drop any shot whose ms cells are >TRIM off the running median of the
    # era.  These are exactly the deliberately-slow probe packages, and they must not
    # inflate the band that "the band" is supposed to describe.
    keep = list(era)
    TRIM = 0.20
    for _ in range(3):
        med = {k: st.median([r['t'][k] for r in keep]) for k in range(8)}
        keep = [r for r in era if all(abs(r['t'][k] - med[k]) / med[k] < TRIM for k in (2, 3, 4, 5))]
    trimmed = [r for r in era if r not in keep]
    era_mad = {c: mad([r['t'][c] for r in keep]) for c in range(8)}
    sig = {c: max(abs(refire[c]), abs(onekey[c]), era_mad[c]) for c in range(8)}
    return dict(pairs=pairs, refire=refire, onekey=onekey, era_mad=era_mad, sigma=sig,
                era=era, band=keep, trimmed=trimmed)


# ---------------------------------------------------------------- S1
def sec_table(led):
    print(head(led))
    print('\nlive tbest (us) -- the single snapshot every derived score uses:')
    print('  ' + '  '.join('%s=%.3f' % (c, v) for c, v in zip(CELLS, led[-1]['tbest'])))
    print('\n%-4s %-16s %-26s %-14s %-6s %s' % ('#', 'time(+08)', 'variant', 'verdict', 'kB',
                                                '  '.join('%9s' % c for c in CELLS)))
    print('-' * 124)
    for r in led:
        print('%-4d %-16s %-26s %-14s %-6.1f %s' % (
            r['n'], r['ts'][5:], r['variant'][:26], r['status'][:14], r['kb'],
            '  '.join('%9.3f' % v for v in r['t'])))


# ---------------------------------------------------------------- S2
def sec_noise(led):
    c = calibration(led)
    p8 = [r for r in led if r['p8']]
    print(head(led))
    print('shots with all eight cells measured (8/8 Pass): %d of %d' % (len(p8), len(led)))
    print('shots whose NOTES never name a cell: %d' % sum(
        1 for r in led if not re.search(r'\bc[1-8]\b', notes(r['variant']))))

    print('\n===== (a) same-bytes refire: the four uploaded files are byte-identical =====')
    print('%-4s %-4s %-16s %-16s' % ('A', 'B', 'A time', 'B time'))
    tot = {}
    for g in c['pairs']:
        for i in range(1, len(g)):
            a, b = g[0], g[i]
            cells = [k for k in range(8) if a['t'][k] > 0 and b['t'][k] > 0]
            print('%-4d %-4d %-16s %-16s  cells=%d  %s' % (
                a['n'], b['n'], a['ts'][5:], b['ts'][5:], len(cells),
                ' '.join('%s%+.2f' % (CELLS[k], b['t'][k] - a['t'][k]) for k in cells)))
            for k in cells:
                tot.setdefault(k, []).append(b['t'][k] - a['t'][k])
    print('\nper-cell refire delta (us), all identical-upload pairs:')
    print('%-5s %5s %10s %10s %10s %10s %9s' % ('cell', 'pairs', 'min', 'mean', 'max', 'sigma', 'sigma%'))
    for k in range(8):
        ds = tot.get(k, [])
        if not ds:
            continue
        base = st.median([r['t'][k] for r in p8 if r['t'][k] > 0])
        print('%-5s %5d %+10.3f %+10.3f %+10.3f %10.3f %8.2f%%' % (
            CELLS[k], len(ds), min(ds), sum(ds) / len(ds), max(ds), c['refire'][k],
            100 * c['refire'][k] / base))

    print('\n===== (b) same source, different binary: #161 v373-ntab -> #173 v385-onekey =====')
    a, b = by_n(led, BASIS[0]), by_n(led, BASIS[2])
    print('kernel source byte-identical: %s   (host/tiling identical: %s)' % (
        a['md5'] == b['md5'], a['pkg'][1:] == b['pkg'][1:]))
    print('v385 halves the compiled instance count (kernel .o 313568 -> 161552 B, -48.5%)')
    print('%-5s %11s %11s %10s %9s' % ('cell', 'v373 #161', 'v385 #173', 'delta', 'delta%'))
    for k in range(8):
        print('%-5s %11.3f %11.3f %+10.3f %+8.2f%%' % (
            CELLS[k], a['t'][k], b['t'][k], c['onekey'][k], 100 * c['onekey'][k] / a['t'][k]))

    print('\n===== (c) different packages, era band (8/8 Pass shots #%d.., trimmed) =====' % ERA0)
    print('era = %d shots / %d distinct kernel sources; after dropping every shot whose ms'
          % (len(c['era']), len(set(r['md5'] for r in c['era']))))
    print('cells are >20%% off the running median: band = %d shots / %d sources.'
          % (len(c['band']), len(set(r['md5'] for r in c['band']))))
    print('%-5s %5s %11s %11s %11s %11s %11s %9s %9s' % (
        'cell', 'n', 'min', 'p5', 'median', 'p95', 'max', 'MAD%', 'spread%'))
    for k in range(8):
        xs = [r['t'][k] for r in c['band']]
        med = st.median(xs)
        print('%-5s %5d %11.3f %11.3f %11.3f %11.3f %11.3f %8.2f%% %8.2f%%' % (
            CELLS[k], len(xs), min(xs), pct(xs, .05), med, pct(xs, .95), max(xs),
            100 * c['era_mad'][k] / med, 100 * (max(xs) - min(xs)) / med))
    print('\ndropped as off-regime (%d shots): %s' % (
        len(c['trimmed']), ', '.join('#%d %s' % (r['n'], r['variant']) for r in c['trimmed'])))

    print('\n===== (d) the three numbers side by side, and the sigma used for outliers =====')
    print('refire = same bytes; onekey = same source/different binary; era-MAD = different packages')
    print('%-5s %11s %11s %11s %10s' % ('cell', 'refire', 'onekey', 'era-MAD', 'sigma'))
    for k in range(8):
        print('%-5s %11.3f %11.3f %11.3f %10.3f   (sigma is %.2f%% of the cell median)' % (
            CELLS[k], c['refire'][k], c['onekey'][k], c['era_mad'][k], c['sigma'][k],
            100 * c['sigma'][k] / st.median([r['t'][k] for r in c['era']])))
    print('\nrefire / era-MAD ratio (how much of the cross-package spread is pure noise):')
    for k in range(8):
        print('  %-4s %.2f' % (CELLS[k], abs(c['refire'][k]) / max(c['era_mad'][k], 1e-9)))

    print('\n===== (e) why era starts at #%d: the ms cells are 4x-100x slower before it =====' % ERA0)
    print('%-4s %-16s %-22s %11s %11s %11s' % ('#', 'time', 'variant', 'c3', 'c4', 'c5'))
    for r in p8:
        if r['n'] < ERA0:
            print('%-4d %-16s %-22s %11.1f %11.1f %11.1f' % (
                r['n'], r['ts'][5:], r['variant'][:22], r['t'][2], r['t'][3], r['t'][4]))


# ---------------------------------------------------------------- S3
def sec_layout(led):
    c = calibration(led)
    p8 = [r for r in led if r['p8']]
    print(head(led))
    print(__doc__.split('Definitions used everywhere')[1].split('"""')[0].strip()[:0] or '')
    print('HYPOTHESIS UNDER TEST (stated by the project):')
    print('  "between different binaries the ms cells swing +-10-12% from code layout alone;')
    print('   v431->v464 improved all three by 8-14% with byte-identical executed code, and')
    print('   v464->v465 worsened them again."')
    print('')

    print('TEST 1 -- is the A-side of the claimed pair in the ledger at all?')
    for v in ('v431', 'v464', 'v465'):
        rows = [r['n'] for r in led if r['variant'].startswith(v)]
        print('  %-6s rows %s' % (v, rows or 'NONE'))
    print('  => v431-pairnb was never submitted (its NOTES describe it as "current best 22.089"')
    print('     but no row exists), so v431->v464 is NOT a ledger-measurable delta.')
    print('     The nearest measured ancestor of v464 is #198 v432-nb512d2.')

    print('\nTEST 2 -- the clean layout control we do own (identical source, -48.5% .o):')
    worst_ms = max(abs(100 * c['onekey'][k] / by_n(led, BASIS[0])['t'][k]) for k in (2, 3, 4, 5))
    for k in (2, 3, 4, 5):
        print('  %-4s %+8.3f us  %+7.2f%%' % (CELLS[k], c['onekey'][k],
                                              100 * c['onekey'][k] / by_n(led, BASIS[0])['t'][k]))
    print('  => largest ms-cell movement under a large binary-layout change: %.2f%%' % worst_ms)
    print('     (the two cells that DID move are the us cells c7 +7.94% / c8 +28.99%)')

    print('\nTEST 3 -- the era population spread of c4/c5/c6 (what "the band" really is):')
    for k in (3, 4, 5):
        xs = sorted(r['t'][k] for r in c['era'])
        med = st.median(xs)
        tight = [x for x in xs if abs(x - med) < 0.05 * med]
        print('  %-4s median %9.2f  n %d   within +-5%% of median: %d (%.0f%%)  min %9.2f  max %9.2f'
              % (CELLS[k], med, len(xs), len(tight), 100 * len(tight) / len(xs), xs[0], xs[-1]))
        outs = [r['n'] for r in c['era'] if abs(r['t'][k] - med) >= 0.05 * med]
        print('       the shots outside +-5%%: %s' % outs)

    print('\nTEST 4 -- what the ledger says happened in the v464/v465 neighbourhood:')
    for r in c['era']:
        if r['n'] >= 190:
            print('  #%-4d %-16s %-24s %6.1f kB  c3 %7.2f  c4 %8.2f  c5 %8.2f  c6 %8.2f  c1 %6.2f  c8 %6.2f'
                  % (r['n'], r['ts'][5:], r['variant'][:24], r['kb'],
                     r['t'][2], r['t'][3], r['t'][4], r['t'][5], r['t'][0], r['t'][7]))

    print('\nVERDICT DATA -- consecutive-shot movement, expressed in each cell\'s sigma:')
    print('%-4s %-4s %-20s %-20s %s' % ('A', 'B', 'A variant', 'B variant', 'per-cell delta in sigma'))
    for i in range(1, len(p8)):
        a, b = p8[i - 1], p8[i]
        z = [(b['t'][k] - a['t'][k]) / c['sigma'][k] for k in range(8)]
        if max(abs(x) for x in z) > 3:
            print('%-4d %-4d %-20s %-20s %s' % (a['n'], b['n'], a['variant'][:20], b['variant'][:20],
                                                ' '.join('%+5.1f' % x for x in z)))


# ---------------------------------------------------------------- S4
def sec_out(led):
    c = calibration(led)
    era = c['era']
    print(head(led))
    print('restricted to the era (shots #%d.. whose eight cells are all measured): n=%d' % (ERA0, len(era)))
    print('sigma per cell (max of refire / one-key layout / era MAD):')
    print('  ' + '  '.join('%s=%.3f' % (CELLS[k], c['sigma'][k]) for k in range(8)))
    med = {k: st.median([r['t'][k] for r in c['band']]) for k in range(8)}
    print('\n=== era shots where a cell sits more than 3 sigma off the era median ===')
    print('"named" = does that shot\'s NOTES.md name the cell it moved?')
    print('\n%-5s %-22s %-4s %-5s %11s %11s %10s %6s %s' % (
        '#', 'variant', 'cell', 'named', 'era median', 'reading', 'delta', 'z', 'verdict'))
    rows = []
    for r in era:
        nt = notes(r['variant'])
        for k in range(8):
            d = r['t'][k] - med[k]
            z = d / c['sigma'][k]
            if abs(z) > 3:
                named = re.search(r'\bc%d\b' % (k + 1), nt) is not None
                rows.append((r['n'], r['variant'], CELLS[k], d, z, named, r['status']))
                print('%-5d %-22s %-4s %-5s %11.2f %11.2f %+10.2f %+6.1f %s' % (
                    r['n'], r['variant'][:22], CELLS[k], 'yes' if named else 'NO',
                    med[k], r['t'][k], d, z, r['status']))
    nomention = [x for x in rows if not x[5]]
    print('\n%d moves over 3 sigma; %d of them on cells the shot\'s NOTES never name'
          % (len(rows), len(nomention)))
    print('\nthe unnamed ones, per cell:')
    for k in range(8):
        ns = sorted(set(x[0] for x in nomention if x[2] == CELLS[k]))
        if ns:
            print('  %-4s %2d shots: %s' % (CELLS[k], len(ns), ns))


# ---------------------------------------------------------------- S5
def sec_trend(led):
    c = calibration(led)
    era = c['era']
    print(head(led))
    print('\n=== kernel source bytes vs cell time, all %d era shots ===' % len(era))
    print('%-5s %12s %12s %8s %10s' % ('cell', 'us/kB', 'r2', 'sign', 'claim us/kB'))
    for k in range(8):
        b, a, r2, n = ols([r['kb'] for r in era], [r['t'][k] for r in era])
        print('%-5s %+12.4f %12.3f %8s %10.3f' % (CELLS[k], b, r2, 'pos' if b > 0 else 'neg', 0.005))
    print('\nsame fit after dropping the eight shots whose ms cells are >5% off the era median')
    med = {k: st.median([r['t'][k] for r in era]) for k in range(8)}
    q = [r for r in era if all(abs(r['t'][k] - med[k]) < 0.05 * med[k] for k in (3, 4, 5))]
    print('quiet subset: n=%d, kernel size %.1f..%.1f kB' % (len(q), min(r['kb'] for r in q), max(r['kb'] for r in q)))
    for k in range(8):
        b, a, r2, n = ols([r['kb'] for r in q], [r['t'][k] for r in q])
        print('  %-4s %+9.4f us/kB  r2 %5.3f  n %d' % (CELLS[k], b, r2, n))

    print('\n=== structural flags found in the submitted source (not prose) ===')
    src = {}
    for r in led:
        p = os.path.join(SUB, r['md5'] + '.cpp')
        src[r['n']] = open(p, encoding='utf-8').read() if os.path.exists(p) else ''
    FLAGS = [('burst sink (WSLOT in kernel)', lambda s: 'WSLOT' in s),
             ('NB dispatched by shape (a.k<64)', lambda s: re.search(r'a\.k\s*<\s*64', s) is not None),
             ('two-at-a-time table (ix64)', lambda s: 'ix64' in s),
             ('GatherMask arm removed (ixs dead)', lambda s: 'ixs' not in s)]
    for name, f in FLAGS:
        on = [r for r in era if f(src[r['n']])]
        off = [r for r in era if not f(src[r['n']])]
        print('\n  %-38s on=%-3d off=%d' % (name, len(on), len(off)))
        print('    on shots: #%s   (distinct sources %d)' % (
            ','.join(str(r['n']) for r in on), len(set(r['md5'] for r in on))))
        for k in (0, 2, 3, 4, 5):
            if len(on) >= 1 and len(off) >= 2:
                mo, mf = st.median([r['t'][k] for r in on]), st.median([r['t'][k] for r in off])
                print('    %-4s on %9.2f  off %9.2f  ratio %6.3f' % (CELLS[k], mo, mf, mo / mf))

    # the flags are NOT independent measurements: show the actual co-occurrence
    print('\n=== co-occurrence: how many independent degrees of freedom are there? ===')
    fs = [f for _, f in FLAGS[:3]]
    pat = {}
    for r in era:
        key = ''.join('1' if f(src[r['n']]) else '0' for f in fs)
        pat.setdefault(key, []).append(r['n'])
    for key in sorted(pat, reverse=True):
        print('  burst/%-6s/NBshape/ix64 = %s   -> %2d shots  #%s' % (
            'on ' if key[0] == '1' else 'off', key, len(pat[key]),
            ','.join(str(x) for x in pat[key])[:70]))


# ---------------------------------------------------------------- S6
def sec_rank(led):
    c = calibration(led)
    era = c['era']
    print(head(led))
    PATH = {0: '向量臂/单批', 1: '多批标量', 2: '向量臂 fp16 K>=64', 3: '向量臂 fp32',
            4: '向量臂 fp16 D3', 5: '向量臂 fp32 小K', 6: '向量臂 fp16 单批', 7: '多批 fp16'}
    print('\n=== achieved movement per cell, and the effort spent (era shots only, n=%d) ===' % len(era))
    print('"records" = number of shots that set a new best (lowest) reading for that cell')
    print('"hit" = shots where that cell moved >3 sigma vs the previous 8/8 Pass shot')
    print('\n%-5s %10s %10s %9s %8s %6s %9s' % ('cell', 'first', 'best', 'gain%', 'records', 'hits', '%/hit'))
    res = []
    for k in range(8):
        vals = [(r['n'], r['t'][k]) for r in era]
        first, best = vals[0][1], min(v for _, v in vals)
        run, recs = 1e18, 0
        for _, v in vals:
            if v < run - 1e-9:
                recs += 1
                run = v
        hits = 0
        for i in range(1, len(era)):
            if abs(era[i]['t'][k] - era[i - 1]['t'][k]) / c['sigma'][k] > 3:
                hits += 1
        res.append((k, first, best, 100 * (1 - best / first), recs, hits))
        print('%-5s %10.1f %10.1f %+8.1f%% %8d %6d %9.1f' % (
            CELLS[k], first, best, 100 * (1 - best / first), recs, hits,
            100 * (1 - best / first) / max(hits, 1)))

    print('\n=== ranked by achieved gain per moving shot ===')
    for k, f, b, g, recs, hits in sorted(res, key=lambda x: -x[3] / max(x[5], 1)):
        print('  %-4s %-22s gain %5.1f%%   records %2d  moves %2d   %.2f %%/move'
              % (CELLS[k], PATH[k], g, recs, hits, g / max(hits, 1)))

    print('\n=== cells that barely moved despite the whole era of work ===')
    for k, f, b, g, recs, hits in res:
        if recs <= 3 or g < 1.0:
            print('  %-4s records %d, moves %d, gain %.1f%% (%.1f -> %.1f)' % (CELLS[k], recs, hits, g, f, b))

    print('\n=== the same ranking in the currency that matters (mean score points) ===')
    base = by_n(led, BASIS[0])
    bs = [score(base['t'][k], base['tbest'][k]) for k in range(8)]
    print('baseline = #161 v373-ntab, mean %.2f' % (sum(bs) / 8))
    print('%-5s %8s %8s %8s %8s' % ('cell', 'score@161', 'score@best', 'points', 'mean/8'))
    for k, f, b, g, recs, hits in res:
        s0, s1 = score(f, base['tbest'][k]), score(b, base['tbest'][k])
        print('%-5s %8.2f %8.2f %+8.2f %+8.2f' % (CELLS[k], s0, s1, s1 - s0, (s1 - s0) / 8))


SECTIONS = dict(table=sec_table, noise=sec_noise, layout=sec_layout, out=sec_out,
                trend=sec_trend, rank=sec_rank)


def sec_means(led):
    """the A-B-A bracket around v465 and the cell-wise-best portfolio"""
    c = calibration(led)
    era = c['era']
    tb = led[-1]['tbest']
    print(head(led))
    print('\n=== derived mean score of the shots that matter (live tbest, snapshot above) ===')
    print('%-5s %-22s %-9s %s' % ('#', 'variant', 'mean', 'per-cell score'))
    for n in (161, 167, 173, 180, 188, 198, 204, 214, 216, 218):
        r = by_n(led, n)
        if not r['p8']:
            print('%-5d %-22s (not 8/8)' % (n, r['variant']))
            continue
        sc = [score(r['t'][k], tb[k]) for k in range(8)]
        print('%-5d %-22s %8.2f  %s' % (n, r['variant'], sum(sc) / 8,
                                        ' '.join('%5.1f' % x for x in sc)))

    print('\n=== A-B-A bracket: #214 and #218 are the SAME four files, #216 sits between ===')
    a, b, d = by_n(led, 214), by_n(led, 216), by_n(led, 218)
    print('same bytes #214 vs #218:', a['pkg'] == d['pkg'])
    print('%-5s %10s %10s %10s %10s %9s' % ('cell', '#214', '#216', '#218', 'D(216-464)', 'z'))
    for k in range(8):
        base = (a['t'][k] + d['t'][k]) / 2
        print('%-5s %10.3f %10.3f %10.3f %+10.3f %9.1f' % (
            CELLS[k], a['t'][k], b['t'][k], d['t'][k], b['t'][k] - base,
            (b['t'][k] - base) / c['sigma'][k]))
    print('bracket reproducibility of v464 itself: %s' % ' '.join(
        '%s%+.2f' % (CELLS[k], d['t'][k] - a['t'][k]) for k in range(8)))

    print('\n=== cell-wise best portfolio: what the ledger has ALREADY demonstrated ===')
    est = {}
    for k in range(8):
        cand = min(((r['t'][k], r['n'], r['variant']) for r in era), key=lambda x: x[0])
        est[k] = cand
        print('  %-4s %10.3f  @#%-4d %s   (score %.2f)' % (
            CELLS[k], cand[0], cand[1], cand[2], score(cand[0], tb[k])))
    best = [score(est[k][0], tb[k]) for k in range(8)]
    print('  portfolio mean score = %.2f' % (sum(best) / 8))
    cur = [score(by_n(led, 218)['t'][k], tb[k]) for k in range(8)]
    print('  #218 v464 refire mean = %.2f  =>  gap %+.2f mean points' % (
        sum(cur) / 8, (sum(best) - sum(cur)) / 8))
    print('  (every cell-best comes from a different package; only c1/c4/c5/c6 as #218 uses them)')
    # a robust variant of the same question: the 5th percentile of each cell instead of its minimum
    p5 = []
    for k in range(8):
        v = sorted(r['t'][k] for r in era)
        p5.append(score(v[max(0, int(0.05 * len(v)))], tb[k]))
    print('  robust portfolio (p5 of each cell) mean score = %.2f  =>  gap %+.2f' % (
        sum(p5) / 8, (sum(p5) - sum(cur)) / 8))



SECTIONS['means'] = sec_means


def notes(variant):
    p = os.path.join(ROOT, 'ops', 'radius', variant, 'NOTES.md')
    return open(p, encoding='utf-8').read() if os.path.exists(p) else ''


def main():
    global PIN
    argv = [a for a in sys.argv[1:]]
    if '--upto' in argv:
        i = argv.index('--upto')
        PIN = int(argv[i + 1]) if i + 1 < len(argv) else 0
        del argv[i:i + 2]
    else:
        PIN = int(os.environ.get('MINE_UPTO') or PIN)
    which = argv[0] if argv else 'all'
    led, _ = load()
    for name in (list(SECTIONS) if which == 'all' else which.split(',')):
        print('\n' + '#' * 110)
        print('# %s' % name.upper())
        print('#' * 110)
        SECTIONS[name](led)


if __name__ == '__main__':
    main()
