import re, sys

p = r'build/revive-hw/REPORT.md'
lines = open(p, 'rb').read().decode('utf-8').split('\n')
blk = []
start = 0
bad = 0


def check(blk, start):
    global bad
    if len(blk) < 2:
        return
    n = [l.count('|') for l in blk]
    if len(set(n)) != 1:
        bad += 1
        print('MISMATCH at line', start, 'counts', n)


for i, l in enumerate(lines):
    if l.strip().startswith('|'):
        if not blk:
            start = i + 1
        blk.append(l)
    else:
        check(blk, start)
        blk = []
check(blk, start)
print('table blocks checked, mismatched blocks =', bad)

bt = [i + 1 for i, l in enumerate(lines) if l.count('`') % 2]
print('lines with odd backtick count:', bt)
print('total lines', len(lines), 'bytes', len(open(p, 'rb').read()))
