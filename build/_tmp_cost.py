# -*- coding: utf-8 -*-
# v2196 NOTES 用：三包的**lane 访问计数**模型账（读 1 + 写 1 各计 1；不是时间！）
# 场景：c2/c8 判题形状 —— al = 1024、nvu = 1000、as = 1024、rem(nq) = 2、l2 = 2*al = 2048
import sys
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

al, nvu, as_, rem = 1024, 1000, 1024, 2
l2 = 2 * al
tl = rem * as_
nwtot = 128


def gathermask(nin, nout):      # 读 nin + 写 nout
    return nin + nout


def dup(cnt):
    return cnt


def two_op(dst_read, cnt):      # Adds / Muls：读 cnt + 写 cnt
    return cnt * 2


def three_op(cnt):              # Mul / Add：读 2 份 + 写 1 份
    return cnt * 3


# ---------------- v2192 父包 ----------------
b = 0
b += 2 * gathermask(2 * al, al)          # 解交错：2 条 GatherMask
b += 2 * dup(nwtot)                      # pmsk：2 条 Duplicate
b += 2 * dup(l2 - 2 * nvu)               # 毒尾：2 条 Duplicate
per_q_2192 = (2 * two_op(0, al)          # Adds ×2（x/y 各一条）
              + 2 * three_op(tl)         # Mul ×2（平方）
              + 1 * three_op(tl))        # Add
b += rem * per_q_2192
V2192 = b

# ---------------- v2194（pE/pO 倍长模板） ----------------
b = 0
tmpl = 0
c = 32
while c <= 2 * al:                       # 倍长：Adds(cnt = 32,64,...,2al) ×2 块
    tmpl += 2 * two_op(0, c)
    c *= 2
b += tmpl
b += dup(l2 - 2 * nvu)                   # 毒尾 1 条
per_q_2194 = (2 * two_op(0, 2 * al)      # Muls(pE) / Muls(pO)：2al lane
              + 1 * three_op(2 * al)     # Add(c0,c0,c1)
              + 1 * three_op(2 * al)     # Sub(raw - c0)：读 raw 与 c0 两份
              + 1 * three_op(2 * al)     # Mul 平方
              + 1 * gathermask(2 * al, al))   # PairReduceSum（2al 进 / al 出）
b += rem * per_q_2194
V2194 = b

# ---------------- v2196（广播 Sub，本包） ----------------
b = 0
b += dup(l2 - 2 * nvu)                   # 毒尾 1 条
per_q_2196 = (1 * three_op(2 * al)       # 广播 Sub（src1 每 8 lane 复用 32 B）
              + 1 * three_op(2 * al)     # Mul 平方
              + 1 * gathermask(2 * al, al))   # PairReduceSum
b += rem * per_q_2196
V2196 = b

print('场景：al=%d nvu=%d as=%d rem=%d l2=%d（c2/c8 判题形状，单核）'
      % (al, nvu, as_, rem, l2))
print('  每查询 lane 访问：v2192 %d / v2194 %d / v2196 %d'
      % (per_q_2192, per_q_2194, per_q_2196))
print('  每核总量        ：v2192 %d / v2194 %d / v2196 %d'
      % (V2192, V2194, V2196))
print('  v2196 / v2192 = %.3f（%+.1f%%）' % (V2196 / V2192, 100.0 * (V2196 / V2192 - 1)))
print('  v2196 / v2194 = %.3f（%+.1f%%）' % (V2196 / V2194, 100.0 * (V2196 / V2194 - 1)))
print('  其中 v2194 的每核模板 %d lane（占其总量 %.1f%%）' % (tmpl, 100.0 * tmpl / V2194))
