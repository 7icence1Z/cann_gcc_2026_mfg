# -*- coding: utf-8 -*-
import sys
sys.stdout.reconfigure(encoding='utf-8')
P = sys.argv[1]
LO, HI = int(sys.argv[2]), int(sys.argv[3])
lines = open(P, encoding='utf-8').read().split('\n')
for i in range(LO, HI + 1):
    print('%5d  %s' % (i, lines[i - 1]))
