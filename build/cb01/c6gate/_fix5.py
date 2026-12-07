import io, sys
sys.stdout.reconfigure(encoding="utf-8")
p = r"build/cb01/c6gate/cov.py"
s = io.open(p, encoding="utf-8", newline="").read()
s = s.replace("""    log('   %-10s %-11s %-5s %6d %6d %7d %7d %7d %7d %8d %6.1f%% %8d %8d %s'
        % (lbl, kk, w, st['nchunk'], st['nrem0'], st['nbs'], st['nsg'], st['bssg'],
           st['neval'], st['nrok'], st['rokcov'],
           100.0 * st['rokcov'] / m if st['neval'] else 0.0, st['tot']['m4q'],
           st['tot']['m4slots'],""",
"""    log('   %-10s %-11s %-5s %6d %6d %7d %7d %7d %7d %6d %8d %6.1f%% %8d %8d %8d %s'
        % (lbl, kk, w, st['nchunk'], st['nrem0'], st['nbs'], st['nsg'], st['bssg'],
           st['neval'], st['nrok'], st['rokcov'],
           100.0 * st['rokcov'] / m if st['neval'] else 0.0, st['tot']['m4q'],
           st['tot']['m4slots'], st['hits'],""")
s = s.replace("""    log('   %-10s %-11s %-5s %6s %6s %7s %7s %7s %7s %8s %7s %8s %8s %8s %s'
        % ('fixture', 'density', 'var', 'chunk', 'rem0', 'bs真', 'sg真', 'bs∧sg', '求值',
           'rowOK真', 'rowOK覆盖', '覆率A', 'm4查询', 'm4槽', 'Σnq==m / 核ok'))""",
"""    log('   %-10s %-11s %-5s %6s %6s %7s %7s %7s %7s %6s %8s %7s %8s %8s %8s %s'
        % ('fixture', 'density', 'var', 'chunk', 'rem0', 'bs真', 'sg真', 'bs∧sg', '求值',
           'rowOK真', 'rowOK覆盖', '覆率A', 'm4查询', 'm4槽', '命中数', 'Σnq==m / 核ok'))""")
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("ok")
