# -*- coding: utf-8 -*-
"""v2122 · c6 的"臂地图"：对 k = 1..63 打印 c6 在 RadiusGlobalCSR 里会落到哪条写回臂。

只做静态推演（复用 build/v2122_c6_audit.py 的 layout_model，逐字对照 radius.cpp L3813-3931），
不编译、不执行。目的是回答一个问题：
    c6（D=2 / fp32 / !seg / k<64 / n<8192）在 T31 里到底会走哪几条**从未在判题机上执行过**的代码？
用法：python -B build/v2122_c6_arms.py [n] [m]
"""
import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from v2122_c6_audit import layout_model   # noqa: E402

# kernel 侧（radius.cpp）—— 与 L3795/L3796 逐字同形
def arms(k):
    kW = ((k & 7) != 0)          # L3795
    kAln = ((k & 3) != 0)        # L3796
    rst = (((k + 7) & ~7) if kW else k)                       # L3814
    qa = ((2 if (k & 1) == 0 else 4) if kAln else 1)          # L3816
    return kW, kAln, rst, qa


def name_of(L):
    """依据 L3813-3931 选中的 (si, qs)，判定写回臂。"""
    if L is None:
        return '回退(RadiusUbDirect)', '出 o0/o1 预算'
    kScal = L['kScal']
    stg = L['stB'] > 0
    if kScal:
        return 'kScal', 'S5/S6 逐命中标量 GM 存 (RADIUS_ROWSCAL, L4870/L5143)'
    if stg:
        return 'staged', 'gST staging (L4873) → S6 GatherMask+Cast(L5053/5056) → DataCopyPad(L5062/L5156)'
    return 'direct', '逐行 Cast+DataCopyPad 直写 (L4862/4876, L5159/5164)'


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 8192
    m = int(sys.argv[2]) if len(sys.argv) > 2 else 65536
    print('=== c6 臂地图  n=%d m=%d  D=2 fp32 !seg ===' % (n, m))
    print('  k  kW kAln rst qa  qInO0  kScal stg   臂          写回指令面')
    hist = {}
    for k in range(1, 64):
        kW, kAln, rst, qa = arms(k)
        L = layout_model(n, m, k, False, 2)
        nm, why = name_of(L)
        hist.setdefault(nm, []).append(k)
        if L is None:
            print('  %2d  %d  %d    %2d  %d    -      -     -    %s' % (k, kW, kAln, rst, qa, nm))
            continue
        print('  %2d  %d  %d    %2d  %d    %d      %d     %d    %-12s %s'
              % (k, kW, kAln, rst, qa, L['qInO0'], L['kScal'], L['stB'] > 0, nm, why))
    print('\n--- 汇总 ---')
    for nm, ks in hist.items():
        print('  %-22s %d 个 k: %s' % (nm, len(ks), ','.join(str(x) for x in ks)))
    print('\n判据：kScal / staged 两条臂的**每一条**指令在 T26/T27 的 c6 上从未执行过'
          '（T26/T27 的 c6 走 RadiusUbDirect，c3/c4/c5 的 k 全是 64 ⇒ kW=false ⇒ 两条臂都进不去）。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
