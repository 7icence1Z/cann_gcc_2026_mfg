import sys
p = 'build/v2026_grand/blk/csr_block.txt'
ls = open(p, encoding='utf-8', newline='').read().split('\n')
lo, hi = int(sys.argv[1]), int(sys.argv[2])
for i in range(lo - 1, min(hi, len(ls))):
    print('%4d|%s' % (i + 1, ls[i]))
