# -*- coding: utf-8 -*-
# =====================================================================
# [v2608-us4lowb] host `blockDim` 的**镜像脚本**：把 `op_host/radius.cpp` L177-L252 那张核数链
#   逐式抄成 Python，用来回答两个问题（都不需要 NPU）：
#     ① 判题八格在**本包**里最终被 `SetBlockDim` 成几块？（父包 v2605 的同一支也跑一遍 ⇒ 逐格比）
#     ② 本包唯一变量（c2 的 cap 20→8）到底命中了哪些格、有没有误伤 c1/c7/c8 或 ms 四格。
#
#   ⚠️ 它是**镜像**，不是真源：真源是 host C++。凡是本脚本与 host 不一致，以 host 为准并回来改这里。
#      所以末尾有一段 `SELF-CHECK`：把每条规则的**门条件字符串**打出来，供人工逐条对行号。
#
#   用法: python -X utf8 -B build/v2608/hostb.py
# =====================================================================
import sys

sys.stdout.reconfigure(encoding='utf-8')

AIV = 40          # 判题机 num_cores_aiv（host CSR 分支 `num_cores_aiv == 40` 已核）


def wide_axis(n, m, d, k):
    # host L64: wide_axis = (n >= 8192) || ((m > 0) && (m * k >= 65536))
    return (n >= 8192) or ((m > 0) and (m * k >= 65536))


def host_b(n, m, d, k, bx, by, aiv=AIV, new_rule=True, small_us=1):
    """返回 (最终 blockDim, 痕迹 dict)。逐式镜像 host L177-L252。"""
    tr = {}
    # L177-L180: block_dim = num_cores_aiv，再按查询数钳
    bd = aiv
    if 0 < m < bd:
        bd = m
    wide = wide_axis(n, m, d, k)
    tr['wide'] = wide
    # L220-L224
    cap = bd if wide else 20
    if not wide:
        halfm = ((m + 1) if m > 0 else 1) // 2
        cap = halfm if halfm < 20 else 20
        if cap < 1:
            cap = 1
        # L236-L240 [v2098] bstar：nq 不变的最小核数
        if m > 0 and cap > 0:
            nq0 = (m + cap - 1) // cap
            bstar = (m + nq0 - 1) // nq0
            if 0 < bstar < cap:
                cap = bstar
    tr['cap0'] = cap
    # L249 [v2564]
    if (not wide) and bx <= 1 and by <= 1 and 64 <= m < 128 and cap > 12:
        cap = 12
        tr['v2564'] = True
    # L250-L252 [v2608] 本包唯一变量
    if new_rule and (not wide) and bx > 1 and m > 0 and 1 <= k <= 8 and m * k <= 1024 and cap > 8:
        cap = 8
        tr['v2608'] = True
    if cap < bd:
        bd = cap
    if bd < 1:
        bd = 1
    tr['cap1'] = cap
    tr['nq'] = -(-m // bd) if m > 0 else 0          # = ceil(m/bd)：每核查询数上界
    return bd, tr


# 判题八格（形状来源：AGENTS §0.3 普查 + v2605 NOTES §7；c2/c8 的 m 是**未定量**，取两支）
CELLS = [
    #  tag        n      m    D  k   bx by  置信度
    ('c1',     2048,   75,  3, 32,  1, 1, 'm=75 已由 M*K=2400,K=32 定；n 未知(<=2048)'),
    ('c2',     2048,   40,  2,  4,  2, 2, 'm 未知(>20)；此处取 40'),
    ('c2',     2048,   28,  2,  4,  2, 2, '同上，取 host 注释里的 28'),
    ('c7',     2048,   75,  3, 32,  1, 1, '同 c1，仅 dtype=fp16'),
    ('c8',     2048,   75,  2,  8,  1, 2, 'm ∈ [64,128)（v2556/v2557 反证）；此处取 75'),
    ('c8',     2048,  100,  2,  8,  1, 2, '同上，取区间另一端'),
    ('c3',    24576,   73,  2, 64,  1, 1, 'ms 格：n∈[16384,24576)'),
    ('c4',    20000,   73,  2, 64,  1, 1, 'ms 格'),
    ('c5',    60000, 5100,  2, 64,  1, 1, 'ms 格：m≈5.1e3'),
    ('c6',     4096, 2048,  2, 32,  1, 1, 'ms 格：m*k=65536 ⇒ wide'),
]


def main():
    print('%-4s %-6s %-5s %-4s %-7s | %-22s | %-22s | %s' % (
        'cell', 'n', 'm', 'bx/by', 'k', '父包 v2605 (B, nq, 规则)', '本包 v2608 (B, nq, 规则)', '判定'))
    print('-' * 132)
    bad = 0
    for tag, n, m, d, k, bx, by, note in CELLS:
        b0, t0 = host_b(n, m, d, k, bx, by, new_rule=False)
        b1, t1 = host_b(n, m, d, k, bx, by, new_rule=True)
        r0 = ','.join([x for x in ('v2564',) if t0.get(x)]) or '-'
        r1 = ','.join([x for x in ('v2564', 'v2608') if t1.get(x)]) or '-'
        if b0 == b1:
            verdict = 'invariant（对照组）'
        else:
            verdict = 'B %d->%d  nq %d->%d' % (b0, b1, t0['nq'], t1['nq'])
        if tag in ('c1', 'c7', 'c8', 'c3', 'c4', 'c5', 'c6') and b0 != b1:
            verdict += '  <<< FAIL 误伤'
            bad += 1
        if tag == 'c2' and b1 != 8:
            verdict += '  <<< FAIL 未命中'
            bad += 1
        print('%-4s %-6d %-5d %-4s %-7d | %-22s | %-22s | %s' % (
            tag, n, m, '%d/%d' % (bx, by), k,
            '%d, nq=%d, %s' % (b0, t0['nq'], r0),
            '%d, nq=%d, %s' % (b1, t1['nq'], r1), verdict))
    print('-' * 132)
    print('注：m(c2)/m(c8)/n(µs 四格) 仍是未定量 ⇒ 每格给了两支；c2 两支都必须命中，c8 两支都必须不动。')
    print('SELF-CHECK 门条件（逐条对 host 行号）：')
    print('  L64   wide_axis = (n>=8192) || (m>0 && m*k>=65536)')
    print('  L177  block_dim = min(num_cores_aiv, m)          [num_cores_aiv=40]')
    print('  L220  cap = wide ? block_dim : 20')
    print('  L222  cap = min(20, ceil(m/2))                   [!wide]')
    print('  L237  bstar = ceil(m/ceil(m/cap)); cap = bstar    [!wide, bstar<cap]')
    print('  L249  cap = 12   if !wide && bx<=1 && by<=1 && 64<=m<128 && cap>12')
    print('  L265  cap = 8    if !wide && bx>1 && m>0 && 1<=k<=8 && m*k<=1024 && cap>8   <<< 本包新增')
    print('  L266  block_dim = min(block_dim, cap)')
    print('RESULT: %s' % ('PASS' if bad == 0 else 'FAIL'))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
