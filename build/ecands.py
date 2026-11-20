# -*- coding: utf-8 -*-
from fractions import Fraction as F
# v156 空探针: p = (E - Sy)/E = 0.01875 = 3/160  ==> Sy = 157E/160 必须整数 ==> 160 | E
p_empty = F(1875, 100000)
print("空探针 p =", p_empty, "= 3/160 ->", p_empty == F(3,160))
print("E 必须满足 160 | E（gcd(157,160)=1）")
print("v164: p=0 且 V=1001 ==> 1001 >= E ==> E <= 1001")
cands = [e for e in range(160, 1002, 160)]
print("候选 E =", cands)
for k, E in enumerate(cands, 1):
    Sy = F(157,160)*E
    print("  E=%4d = 32*%-3g  Sy=%s  每查询填 %.2f/32" % (E, E//32, Sy, float(Sy)/ (E//32)))
print()
print("v165 用 V=101（奇数、< 全部候选）:")
for E in cands:
    print("   E=%4d -> p = 0.5 - 101/(2*%d) = %.7f" % (E, E, 0.5 - 101.0/(2*E)))
