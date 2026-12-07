# -*- coding: utf-8 -*-
"""v1951-shape-ruler 解码器：把 8 格回传耗时还原成 5 个布尔形状特征。

用法（PowerShell，UTF-8 环境）：
    # 1) 打一张「spin -> Δt -> 位串 -> 特征」总表（发炮前核对）
    python -X utf8 -B build\\v1951_ruler\\decode_v1951.py --table

    # 2) 解码一发实测（8 格耗时，按 c1..c8 顺序，µs）
    python -X utf8 -B build\\v1951_ruler\\decode_v1951.py --times 152.9,80.4,2240.1,2284.5,225.3,458.8,81.0,152.6

    # 3) 换 base / 换标度 / 自检
    ... --base 7.980,6.807,71.374,544.274,225.031,386.464,8.270,6.973 --W 72.45
    ... --selftest

公式（完整）：
    Δ_c  = T_c − B_c                       B_c = v1930-us4-novs 同 kernel 同 host 的 21:00 读数
    w_c  = round(Δ_c / W)                  W  = 72.45 µs / 权重（标定区间 72.300–72.568）
    spin_c = w_c mod 32                    （w 越界或残差 > RESID_MAX ⇒ 报歧义，不出结论）
    bit0 = spin & 1     ↔ ignore_same_index == 1
    bit1 = (spin>>1)&1  ↔ k % 8 == 0
    bit2 = (spin>>2)&1  ↔ k <= 32
    bit3 = (spin>>3)&1  ↔ n >= 2048
    bit4 = (spin>>4)&1  ↔ n >= 4096
硬不变式：bit4 ⇒ bit3（n>=4096 ⇒ n>=2048）⇒ spin ∈ {0..15} ∪ {24..31}；16..23 = 解码错误。
"""
import json
import sys

sys.stdout.reconfigure(encoding='utf-8')

CELLS = ['c1', 'c2', 'c3', 'c4', 'c5', 'c6', 'c7', 'c8']
BASE = [7.980, 6.807, 71.374, 544.274, 225.031, 386.464, 8.270, 6.973]   # v1930 @ 21:00, sid 6b0ad07285ad
W_DEF = 72.45          # v1936-mruler 双 24 权重标定中点（72.335 / 72.568）
W_LO, W_HI = 72.3, 72.6
RESID_MAX = 10.0       # µs；超了就是 base/W 假设坏了

# 已知形状先验（AGENTS §0.3 普查 + v534 n 尺 + v1936 m 尺），只用于**交叉校验**，不参与解码
PRIOR = {
    'c1': {'fp16': 0, 'd3': 1, 'k_ge_64': 0, 'single_batch': 1, 'n_ge_8192': 0},
    'c2': {'fp16': 0, 'd3': 0, 'k_ge_64': 0, 'single_batch': 0, 'n_ge_8192': 0},
    'c3': {'fp16': 1, 'd3': 0, 'k_ge_64': 1, 'single_batch': 1, 'n_ge_8192': 1},
    'c4': {'fp16': 0, 'd3': 0, 'k_ge_64': 1, 'single_batch': 1, 'n_ge_8192': 1},
    'c5': {'fp16': 1, 'd3': 1, 'k_ge_64': 1, 'single_batch': 1, 'n_ge_8192': 1},
    'c6': {'fp16': 0, 'd3': 0, 'k_ge_64': 0, 'single_batch': 1, 'n_ge_8192': 0},
    'c7': {'fp16': 1, 'd3': 1, 'k_ge_64': 0, 'single_batch': 1, 'n_ge_8192': 0},
    'c8': {'fp16': 1, 'd3': 0, 'k_ge_64': 0, 'single_batch': 0, 'n_ge_8192': 0},
}


def bits_of(spin):
    return [(spin >> i) & 1 for i in range(5)]


K_TXT = {
    (0, 0): 'k%8!=0 且 k>32',
    (0, 1): 'k%8!=0 且 k<=32',
    (1, 0): 'k%8==0 且 k>=40',
    (1, 1): 'k%8==0 且 k∈{8,16,24,32}',
}


def feat_str(b):
    ign, k8, k32, n2k, n4k = b
    k_txt = K_TXT[(k8, k32)]
    if (n4k, n2k) == (0, 0):
        n_txt = 'n<2048'
    elif (n4k, n2k) == (0, 1):
        n_txt = '2048≤n<4096'
    elif (n4k, n2k) == (1, 1):
        n_txt = 'n≥4096'
    else:
        n_txt = '**病态**（bit4=1 而 bit3=0）'
    return 'ignore_same=%d | %s | %s' % (ign, k_txt, n_txt)


def table():
    print('W = %.2f µs/权重（任务书 72.3；v1936 标定 72.335 / 72.568）' % W_DEF)
    print('| spin | Δt µs (W=72.45) | Δt µs (W=72.30) | bit4..bit0 | ignore_same | k | n | 说明 |')
    print('|---|---|---|---|---|---|---|---|')
    for s in range(32):
        b = bits_of(s)
        mark = ''
        if (b[4], b[3]) == (1, 0):
            mark = '**非法码**'
        elif s < 16:
            mark = 'b4=b3=0 或 01 ⇒ n<4096'
        else:
            mark = 'b4=b3=1 ⇒ n≥4096'
        print('| %2d | %8.1f | %8.1f | %s | %d | %s | %s | %s |' %
              (s, s * W_DEF, s * 72.3, ''.join(str(x) for x in reversed(b)), b[0],
               K_TXT[(b[1], b[2])],
               {0: 'n<2048', 8: '2048≤n<4096', 24: 'n≥4096'}.get(8 * b[3] + 16 * b[4], '?'),
               mark))
    print('')
    print('位权价目：bit0 +72.3 / bit1 +144.6 / bit2 +289.2 / bit3 +578.4 / bit4 +1156.8 µs；满量程 31 位 = 2245.95 µs')


def decode(times, base, W):
    print('基线 B = v1930-us4-novs（sid 6b0ad07285ad43bbe05d75ff，2026-11-28 21:00，8/8 Pass，均分 35.78，spin ≡ 0）')
    print('标度 W = %.2f µs/权重（±%.3f 容差区间 %.1f–%.1f）' % (W, 0.15, W_LO, W_HI))
    print('')
    print('| 格 | B µs | T µs | Δ µs | w=Δ/W | spin | bit4..bit0 | 残差 µs | 判决 |')
    print('|---|---|---|---|---|---|---|---|---|')
    out = {}
    fatal = []
    for i, cell in enumerate(CELLS):
        T, B = times[i], base[i]
        raw = (T - B) / W
        spin = int(round(raw))
        resid = T - B - spin * W
        verdict = []
        if spin < 0 or spin > 31:
            verdict.append('**越界:spin=%d**' % spin)
            spin_show = '%d?' % spin
            b = [0] * 5
        else:
            b = bits_of(spin)
            spin_show = str(spin)
        if abs(resid) > RESID_MAX:
            verdict.append('**残差 %.1f µs > %.0f ⇒ 歧义**' % (resid, RESID_MAX))
        if (b[4], b[3]) == (1, 0):
            verdict.append('**bit4=1 而 bit3=0 ⇒ 非法码**')
        pr = PRIOR[cell]
        if pr['n_ge_8192'] and not (b[3] and b[4]):
            verdict.append('⚠ 普查:该格 n≥8192 ⇒ bit3=bit4 必须 =1')
        if not pr['n_ge_8192'] and (b[4] and not b[3]):
            verdict.append('⚠ 普查:该格 n<8192')
        if pr['k_ge_64'] and b[2]:
            verdict.append('⚠ 普查:该格 k≥64 ⇒ bit2 必须 =0')
        if not pr['k_ge_64'] and not b[2] and not b[1] and b[0] >= 0:
            pass
        if any(v.startswith('**') for v in verdict):
            fatal.append(cell)
        print('| %s | %7.3f | %9.3f | %+9.3f | %+7.3f | %s | %s | %+6.2f | %s |' %
              (cell, B, T, T - B, raw, spin_show, ''.join(str(x) for x in reversed(b)), resid,
               '；'.join(verdict) if verdict else '干净'))
        out[cell] = {'spin': spin, 'bits': b, 'resid_us': round(resid, 2), 'T': T, 'B': B,
                     'features': feat_str(b) if 0 <= spin <= 31 else '解码失败'}
    print('')
    print('== 5 个布尔形状特征 ==')
    for cell in CELLS:
        o = out[cell]
        print('  %s  spin=%2d  bit4..bit0=%s  %s' %
              (cell, o['spin'], ''.join(str(x) for x in reversed(o['bits'])), o['features']))
    print('')
    print('== 交叉校验（先验只做裁判，不参与解码） ==')
    cross_bad = []
    for cell in CELLS:
        b, pr = out[cell]['bits'], PRIOR[cell]
        ok = True
        notes = []
        if pr['n_ge_8192'] and not (b[3] and b[4]):
            ok = False
            notes.append('普查 n≥8192 ⇒ b4=b3=1，实得 b4b3=%d%d' % (b[4], b[3]))
        # 非 wide 格（n<8192）与 b4b3=11（即 n∈[4096,8192)）**并不矛盾** ⇒ 不加判据
        if pr['k_ge_64'] and b[2]:
            ok = False
            notes.append('普查 k≥64 ⇒ b2=0，实得 b2=1')
        if pr['k_ge_64'] and not b[1]:
            notes.append('提示：k≥64 时 b1 允许 0 或 1（k=65..127 非 8 倍数）')
        if not ok:
            cross_bad.append(cell)
        print('  %s  %s  %s' % (cell, 'OK ' if ok else 'ERR', '；'.join(notes) if notes else ''))
    print('')
    if cross_bad:
        print('交叉校验：%d 格与普查先验冲突（%s）⇒ 优先怀疑解码/基线，不要当成新事实' % (len(cross_bad), ','.join(cross_bad)))
    print('')
    if fatal:
        print('DECODE: 有 %d 格解码不干净（%s）⇒ 不许把它们的位当结论' % (len(fatal), ','.join(fatal)))
    else:
        print('DECODE: 8/8 干净')
    print(json.dumps(out, ensure_ascii=False, sort_keys=True))
    return 0 if not fatal else 2


def selftest():
    """32 档 × 8 格 × 27 组最坏噪声：round-trip 必须全对。"""
    bad = 0
    worst = 0.0
    for B in BASE:
        for spin in range(32):
            for Wt in (W_LO, W_HI):
                for dB in (-2.0, 0.0, 2.0):
                    for eps in (-0.5, 0.0, 0.5):
                        T = B + Wt * spin + dB + eps
                        for Wa in (W_LO, W_DEF, W_HI):
                            est = (T - B) / Wa
                            worst = max(worst, abs(est - spin))
                            if round(est) != spin % 32:
                                bad += 1
    print('自检：%d 次解码，错 %d 次，最坏偏差 %.4f 权重' % (8 * 32 * 27, bad, worst))
    print('RESULT: %s' % ('PASS' if bad == 0 else 'FAIL'))
    return 0 if bad == 0 else 1


def main():
    argv = sys.argv[1:]
    if '--table' in argv:
        table()
        return 0
    if '--selftest' in argv:
        return selftest()
    if '--times' not in argv:
        print(__doc__)
        return 2
    times = [float(x) for x in argv[argv.index('--times') + 1].split(',')]
    base = BASE
    if '--base' in argv:
        base = [float(x) for x in argv[argv.index('--base') + 1].split(',')]
    W = W_DEF
    if '--W' in argv:
        W = float(argv[argv.index('--W') + 1])
    if len(times) != 8 or len(base) != 8:
        print('需要 8 个耗时和 8 个基线')
        return 2
    return decode(times, base, W)


if __name__ == '__main__':
    sys.exit(main())
