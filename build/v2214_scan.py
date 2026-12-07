# -*- coding: utf-8 -*-
"""v2214 scratch: scan ledgers for c4 Stage-5 sizing evidence (al / nb / 238us)."""
import io, glob, re, sys, os

pats = [
    r'\bal\s*[=≈]\s*\d+', r'nb\s*=\s*\d+', r'TbB', r'238', r'Stage\s*5', r'阶段\s*5',
    r'768', r'237', r'421', r'419', r'196',
]
roots = ['build/w_c4c5_2x', 'build/c4_big_gain', 'build/c4_250us', 'build/v2200_sortcsr',
         'build/v2208_c4_hist2', 'build/v2209_out', 'build/v2202_out', 'build/v2204_c4_arch']
files = []
for r in roots:
    files += glob.glob(r + '/**/*.md', recursive=True)
    files += glob.glob(r + '/*.md')
files += glob.glob('ops/radius/v2202-c5-cidfold/NOTES.md')
files += glob.glob('ops/radius/v2204-c4-kwin/NOTES.md')
files += glob.glob('ops/radius/v2208-c4-hist2/NOTES.md')
files = sorted(set(f for f in files if os.path.isfile(f)))

for f in files:
    try:
        t = io.open(f, encoding='utf-8', errors='ignore').read()
    except Exception:
        continue
    hits = 0
    for ln, line in enumerate(t.split('\n'), 1):
        if re.search(r'(阶段\s*5|Stage\s*5|nb\s*=|TbB|\bal\b.*(768|512|640|384)|238\s*(µs|us))', line):
            hits += 1
            if hits <= int(sys.argv[1] if len(sys.argv) > 1 else 12):
                print(f'{f}:{ln}: {line.strip()[:220]}')
    if hits:
        print(f'--- {f}: {hits} hits ---')
