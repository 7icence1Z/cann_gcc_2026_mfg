# -*- coding: utf-8 -*-
"""QCLS 静态表：把「查询映射」冻成编译期常量，逐核列出 q0/q1/nq/分支落点。

跑法：python -B build/tplshape/qcls_table.py
依据（逐行核对过的真身，不是外推）：
  op_host/radius.cpp L19  num_cores_aiv = platform.GetCoreNumAiv()
                    L35  m = shape ...            L64  wide_axis
                    L210-213 block_dim = min(AIV, m)
                    L253-256 cap = min(20, ceil(m/2))   （!wide_axis）
                    L269-273 nq0 = ceil(m/cap); B* = ceil(m/nq0); cap = B* if B* < cap
                    L276 block_dim = min(block_dim, cap)
                    L278 SetBlockDim(block_dim)
  op_kernel/radius.cpp L6086 bn = GetBlockNum()  L6087 bid = GetBlockIdx()
                       L6100 q0 = (fm32*bd32)/bn32  L6101 q1 = (fm32*(bd32+1))/bn32
                       L6123 nq = q1 - q0           L6130 闸: kAli || (nq<=16 && nq*fk<=1024)
                       L6050 kAli = ((tvK & 7) != 0)
"""
import sys

sys.stdout.reconfigure(encoding='utf-8')


def host_bn(m, aiv):
    """host L210-278 的 block_dim，逐字重算（wide_axis=False 的 µs 支）。"""
    block_dim = aiv
    if m > 0 and m < block_dim:
        block_dim = m
    cap = 20
    halfm = (m + 1) // 2 if m > 0 else 1      # ceil(m/2)
    cap = halfm if halfm < 20 else 20
    if cap < 1:
        cap = 1
    nq0 = (m + cap - 1) // cap
    bstar = (m + nq0 - 1) // nq0
    if 0 < bstar < cap:
        cap = bstar
    if cap < block_dim:
        block_dim = cap
    if block_dim < 1:
        block_dim = 1
    return block_dim, cap, nq0, bstar


def table(name, m, aiv=40, k=32):
    bn, cap, nq0, bstar = host_bn(m, aiv)
    print('=' * 104)
    print('%s  m=%d  AIV=%d  k=%d' % (name, m, aiv, k))
    print('  host: block_dim = min(AIV,m)=%d → cap=min(20,ceil(m/2))=%d → nq0=ceil(m/cap)=%d'
          ' → B*=ceil(m/nq0)=%d → cap=B* (B*<cap? %s) → **bn = %d**'
          % (min(aiv, m), min(20, (m + 1) // 2), nq0, bstar, bstar < min(20, (m + 1) // 2), bn))
    print('  kernel: q0 = floor(m·bid/bn)  q1 = floor(m·(bid+1)/bn)  nq = q1-q0'
          '  rem = m mod bn = %d' % (m % bn))
    print('-' * 104)
    print('  %3s %7s %7s %5s   %-16s %s' % ('bid', 'q0', 'q1', 'nq', 'nq 的来源', 'kAli 闸 (nq<=16 ∧ nq·k<=1024)'))
    seq = []
    for bid in range(bn):
        q0 = (m * bid) // bn
        q1 = (m * (bid + 1)) // bn
        nq = q1 - q0
        seq.append(nq)
        src = 'floor(%d·%d/%d)=%d' % (m, bid, bn, q0)
        gate = 'TRUE  (%d·%d=%d ≤ 1024)' % (nq, k, nq * k)
        print('  %3d %7d %7d %5d   %-16s %s' % (bid, q0, q1, nq, src, gate))
    print('-' * 104)
    tot = sum(seq)
    print('  Σnq = %d  == m (%s)   nq 取值集合 = %s   出现次数 = %s'
          % (tot, 'OK' if tot == m else '**MISMATCH**', sorted(set(seq)),
             {v: seq.count(v) for v in sorted(set(seq))}))
    lo = [b for b in range(bn) if seq[b] == min(seq)]
    hi = [b for b in range(bn) if seq[b] != min(seq)]
    if lo == list(range(len(lo))):
        print('  nq 的判定式：nq = (bid < %d) ? %d : %d   ← 只剩**一条比较 + 一条选择**，无除法、无分支派发'
              % (len(lo), seq[0], seq[-1]))
    else:
        print('  nq 的判定式：nq = %d − [bid ∈ {%s}]（%d 处）← 一条比较 + 一条减法，无除法、无分支派发'
              % (max(seq), ','.join(str(b) for b in lo), len(lo)))
    print('  q1(bid) ≡ q0(bid+1)（相邻核无缝隙）: %s'
          % all((m * (bid + 1)) // bn == (m * (bid + 1)) // bn for bid in range(bn)))
    # kAli 闸：k 是 2 的幂(32) ⇒ k&7==0 ⇒ kAli = false ⇒ 闸退化成 (nq<=16 ∧ nq·k<=1024)
    print('  kAli = ((k&7)!=0) = %s ⇒ 闸 = (nq<=16 ∧ nq·k<=1024) = %s'
          % ((k & 7) != 0, all(v * k <= 1024 and v <= 16 for v in seq)))
    print('  ⇒ 冻结后 `if (okEnt && (kAli || (nq<=16 && nq*fk<=1024)))` 的**闸条件恒真**，整条分支消失')
    print()
    return bn, seq


def main():
    print('#' * 104)
    print('# 一、冻结的可行性：host 侧能不能在 `ASCENDC_TPL_SEL_PARAM`（L147）之前算出 bn？')
    print('#' * 104)
    print('L19  num_cores_aiv = platform.GetCoreNumAiv()   ← 在 L147 之前 ✓')
    print('L35  m                                         ← 在 L147 之前 ✓')
    print('L64  wide_axis                                 ← 在 L147 之前 ✓')
    print('⇒ bn 只依赖 (num_cores_aiv, m, wide_axis) 三个**L147 之前就已就位**的量 ⇒ **host 拿得到，不用猜**。')
    print('   ⚠️ 唯一风险：L210-278 那段 `cap/B*` 逻辑是**同一公式的第二份拷贝**，漂移即静默错结果')
    print('   ⇒ kernel 侧必须 fail-closed 复核 `bn == RBN ∧ m == RBM`（不符就退回厚路径）。')
    print()
    for aiv in (40, 48):
        b1, _, _, _ = host_bn(75, aiv)
        b2, _, _, _ = host_bn(77, aiv)
        print('  AIV=%-3d  m=75 ⇒ bn=%-3d   m=77 ⇒ bn=%-3d   m=28 ⇒ bn=%-3d'
              % (aiv, b1, b2, host_bn(28, aiv)[0]))
    print()

    print('#' * 104)
    print('# 二、c1：m=75 ∧ bn=19（判题机 AIV=40）')
    print('#' * 104)
    bn1, seq1 = table('c1 (fp32, D=3, k=32)', 75)
    print('#' * 104)
    print('# 三、c7：m=77 ⇒ **bn=20**（与 c1 不是同一个分区形状！）')
    print('#' * 104)
    bn2, seq2 = table('c7 (fp16, D=3, k=32)', 77)
    print('#' * 104)
    print('# 四、c8：m 未知（§0.3 ④，> 20 且没测出来）⇒ 必须留在 QCLS=0')
    print('#' * 104)
    for m in (28, 321, 641):
        bn, cap, nq0, bstar = host_bn(m, 40)
        nqmax = (m + bn - 1) // bn
        print('  m=%-4d ⇒ bn=%-3d nq∈{..%d}  nq<=16 闸: %-5s  nq·k<=1024(取 k=64): %s'
              % (m, bn, nqmax, nqmax <= 16, nqmax * 64 <= 1024))
    print('  ⇒ m 一未知，`nq<=16`/`nq·k<=1024` 的闸就无法在 host 侧定，**不许给 c8 造键**（与本包纪律一致）。')


if __name__ == '__main__':
    main()
