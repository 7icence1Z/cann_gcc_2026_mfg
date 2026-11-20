# -*- coding: utf-8 -*-
"""第 161 炮 v373-ntab：造表只造**会被读到**的项。

唯一变量 = 两张索引表（ix / ixs）的构造长度：NB -> ntab = min(NB, n)。

为什么可证安全（不是"应该没问题"）：
  ① 分块循环 L1097-1099：`valid = min(n - nbase, NB)`、`nvu = valid`、`al = ceil64(valid)`
     ⇒ 每一块的 nvu <= min(n, NB)，且**第一块就取到这个上界**。
  ② 两张表的全部读点只有两处，计数都是 nvu：
       L1121-1123  Gather(c0/c1/c2, raw, ix,  {0,4,8}, nvu)
       L1170       GatherMask(sel, ixs, mask, true, nvu, ...)
     ⇒ 读到的下标恒落在 [0, nvu) ⊆ [0, ntab)。
  ③ n >= NB 时 ntab == NB ⇒ 循环界与原代码**逐字相同**，精确 no-op（最坏情况 = 什么都不变）。
  ④ 不新增任何 API、不改 UB 布局、不改写序、不改 dtype ⇒ 无 RE 面（唯一新代码是一个整数 min）。

收益面：造表是**每核一次性**开销（在分块循环之前），2×2048 次标量 SetValue。
  n < NB 的格子上少造 (NB-n)×2 次。c8 是 m=20/blockDim=20 的固定开销格，若它的 n < 2048 收益显著。
"""
import hashlib
import io
import os
import shutil
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v368-bxone')
DST = os.path.join(ROOT, 'ops', 'radius', 'v373-ntab')

OLD_LOOP = 'for (uint32_t e = 0; e < (uint32_t)NB; ++e)'
NEW_LOOP = 'for (uint32_t e = 0; e < ntab; ++e)'

ANCHOR = '#if !NRC_GM_PLANE\n    // 字节偏移表'

INS = """// ===== [v373 · 第 161 炮] 造表只造**会被读到**的项（本炮唯一变量）=====
    // 可证性：L1097-1099 `valid = min(n-nbase, NB)`、`nvu = valid` ⇒ 任何块的 nvu <= min(n, NB)；
    //   两张表的读点只有 `Gather(...,nvu)`（L1121-1123，拆平面）与 `GatherMask(...,nvu)`（L1170，命中压实）
    //   ⇒ 读到的下标恒 < min(n, NB)。n >= NB 时 ntab == NB ⇒ 与原循环界逐字相同（精确 no-op）。
    // 账单：建表在分块循环**之前**，是每核一次性开销（2 x NB 次标量 SetValue）；
    //   n < NB 的格子上少造 (NB-n) x 2 次。c8 是固定开销格，若其 n < 2048 收益显著。
    const uint32_t ntab = (uint32_t)((n < NB) ? n : NB);

"""


def main():
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    pn = os.path.join(DST, 'NOTES.md')
    if os.path.isfile(pn):
        os.remove(pn)
    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    with io.open(kp, encoding='utf-8', newline='') as f:
        txt = f.read()
    assert '\r\n' not in txt, '源文件已有 CRLF'

    # ---- 1) 两处循环界 NB -> ntab ----
    n_loop = txt.count(OLD_LOOP)
    assert n_loop == 2, '造表循环应恰有 2 处，实际 %d' % n_loop
    txt = txt.replace(OLD_LOOP, NEW_LOOP)
    assert txt.count(OLD_LOOP) == 0

    # ---- 2) 在两张表之前插入 ntab 定义 ----
    assert txt.count(ANCHOR) == 1, '锚点不唯一：%d' % txt.count(ANCHOR)
    txt = txt.replace(ANCHOR, INS + ANCHOR, 1)
    assert txt.count('const uint32_t ntab = ') == 1

    # ---- 3) 结构与范围自检 ----
    assert txt.count('ntab') == INS.count('ntab') + n_loop, 'ntab 出现次数异常'

    with io.open(kp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)

    b = open(kp, 'rb').read()
    print('kernel bytes = %d   lines = %d' % (len(b), txt.count('\n') + 1))
    print('md5 = %s' % hashlib.md5(b).hexdigest().upper())
    print('CRLF = %d   控制字符 = %d' % (b.count(b'\r\n'),
          len([c for c in txt if ord(c) < 0x20 and c not in '\n\t'])))
    print('  IX 造表界 = ntab : %s' % ('YES' if NEW_LOOP in txt else 'NO'))
    print('  残留 (uint32_t)NB 循环 : %d' % txt.count(OLD_LOOP))
    print('  CreateVecIndex/ArithProgression/Muls : %d / %d / %d'
          % (txt.count('CreateVecIndex('), txt.count('ArithProgression'),
             txt.count('Muls(')))


main()
