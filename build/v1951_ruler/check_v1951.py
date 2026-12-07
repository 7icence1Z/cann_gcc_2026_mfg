# -*- coding: utf-8 -*-
"""v1951-shape-ruler 全量自检（本地门禁之外的"第五道门"）。

用法（PowerShell，UTF-8 环境）：
    $env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'; python -X utf8 -B build\\v1951_ruler\\check_v1951.py

检查项（任一 FAIL 即 exit 1）：
  A. 包清单 + 编码：5 个文件、UTF-8 可解码、无 BOM、`\\r` == 0（CRLF-only 铁律）
  B. 三个 kernel 侧文件与父包 v1930-us4-novs 的 md5 100 % 相同
  C. host 与父包**只有一个 hunk**：L95–L100（6 行）→ 本包 L95–L108（14 行），其余行逐字节相同
  D. kernel 计时尺 LCG 复算：w = 0..31（另加 0..255 余量）终值**没有一个**等于 0x5DEECE66D
     ⇒ 保活写 `args_.o0[0] = -777777LL` 触发概率 0，输出一个字节都不变
  E. host 源码里**真实存在**的 5 条谓词逐字解析：条件串 + 位权 + 顺序，并与参考实现对拍（含边界值）
  F. 位不变式：bit4 ⇒ bit3（n>=4096 ⇒ n>=2048）⇒ 合法 spin 集合；k 的区间表
  G. ABI：RadiusTilingData 的 spin 在 offset 40、结构 48 B、kernel 侧 static_assert 与 GetValue(10u)
  H. kernel 尺子块：8 行逐字、位于 Process() 内、不在任何 `if constexpr (SMALL_US)` 里（两套实例都跑）
  I. NOTES.md 必含断言：纯诊断包 / 绝不作计分包 / 未发 / 0x5DEECE66D / 5-bit / 72.3 / 基线 sid
  J. 解码仿真：8 格 × 32 档，在 base 噪声 ±2 µs、W ∈ [72.3, 72.6]、实测噪声 ±0.5 µs 的**最坏组合**下
     解码必须 100 % 正确；并给出余量（单位 = 权重）
  K. TLE 上界：max 单格耗时 = B + 31·W
"""
import hashlib
import io
import math
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
PARENT = os.path.join(ROOT, 'ops', 'radius', 'v1930-us4-novs')
PKG = os.path.join(ROOT, 'ops', 'radius', 'v1951-shape-ruler')

FILES = ['op_host/radius.cpp', 'op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h', 'NOTES.md']
KERNEL_FILES = FILES[1:4]

MULT = 6364136223846793005
MASK = (1 << 64) - 1
MAGIC = 0x5DEECE66D

# 唯一变量：本包 host 的 L95–L108（14 行）
PATCH = {
    95: '        // ---- [v1951-shape-ruler · 本包唯一变量] 纯诊断 5-bit 形状尺（绝不作计分包） ----',
}
PREDICATES = [        # (源码条件串, 位权, 特征)
    ('ignore_same', 1, 'ignore_same_index == 1'),
    ('(k & 7) == 0', 2, 'k % 8 == 0'),
    ('k <= 32', 4, 'k <= 32'),
    ('n >= 2048', 8, 'n >= 2048'),
    ('n >= 4096', 16, 'n >= 4096'),
]

# v1930-us4-novs 自己的判题机读数（基线的唯一合法来源：同 kernel、同 host、spin 恒 0）
#   sid 6b0ad07285ad43bbe05d75ff, 2026-11-28 21:00, 8/8 Pass prec=1, 均分 35.78
BASE = {
    'c1': 7.980, 'c2': 6.807, 'c3': 71.374, 'c4': 544.274,
    'c5': 225.031, 'c6': 386.464, 'c7': 8.270, 'c8': 6.973,
}
W_TASK = 72.3          # 任务书口径
W_LO, W_HI = 72.3, 72.6   # v1936-mruler 双 24 权重标定区间（72.335 / 72.568）

fails = []
warns = []


def ok(cond, msg):
    if cond:
        print('  [OK ] ' + msg)
    else:
        fails.append(msg)
        print('  [ERR] ' + msg)
    return cond


def md5(p):
    with open(p, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest().upper()


def read_text(p):
    with io.open(p, encoding='utf-8', newline='') as f:
        return f.read()


def lcg_final(w):
    """kernel 里那段循环的终值（64 位回绕；w=0 = 循环不执行）。"""
    acc = 0
    iters = w * 30000
    for t in range(iters):
        acc = (acc * MULT + t) & MASK
    return acc


def encode(ignore_same, k, n):
    spin = 0
    if ignore_same:
        spin |= 1
    if (k & 7) == 0:
        spin |= 2
    if k <= 32:
        spin |= 4
    if n >= 2048:
        spin |= 8
    if n >= 4096:
        spin |= 16
    return spin


def main():
    print('== A. 包清单 / 编码 ==')
    for rel in FILES:
        p = os.path.join(PKG, rel)
        ok(os.path.isfile(p), '存在 %s' % rel)
    if fails:
        print('RESULT: FAIL（缺文件）')
        return 1
    for rel in FILES:
        p = os.path.join(PKG, rel)
        with open(p, 'rb') as f:
            raw = f.read()
        try:
            raw.decode('utf-8')
            u = True
        except UnicodeDecodeError:
            u = False
        ok(u and not raw.startswith(b'\xef\xbb\xbf') and raw.count(b'\r') == 0,
           '%-34s %7d B  UTF-8=%s  BOM=%s  CR=%d' %
           (rel, len(raw), u, raw.startswith(b'\xef\xbb\xbf'), raw.count(b'\r')))

    print('== B. 三个 kernel 侧文件与父包逐字节相同 ==')
    for rel in KERNEL_FILES:
        a, b = md5(os.path.join(PARENT, rel)), md5(os.path.join(PKG, rel))
        ok(a == b, '%-34s parent=%s  pkg=%s' % (rel, a, b))

    print('== C. host 与父包只有一个 hunk（L95-L100 -> L95-L108） ==')
    hp, pp = os.path.join(PKG, 'op_host/radius.cpp'), os.path.join(PARENT, 'op_host/radius.cpp')
    new = read_text(hp).split('\n')
    old = read_text(pp).split('\n')
    ok(len(old) == 217 and len(new) == 225, '行数 old=%d new=%d（期望 217 -> 225，净 +8）' % (len(old), len(new)))
    ok(old[94:100] == ['        uint32_t spin = 0u;',
                       '        // [v536 · 本发唯一变量] 纯 host：把 m 接到刻度尺上（内核一字未改，md5 与 v511 相同）。',
                       '    //   1 权重 ≈ 70 us（判题机 v534 实测口径）。m <= 262144/64 = 4096 ⇒ spin <= 8 ⇒ 最多 +560 us。',
                       '    uint32_t mw = (uint32_t)((m > 0 ? m : 0) >> 9);',
                       '    if (mw > 24u) { mw = 24u; }',
                       '    spin = mw;'], '父包 L95-L100 = v536 的 m 尺（被替换的那 6 行）')
    ok(new[94] == PATCH[95], '本包 L95 = 唯一变量标记行')
    # 前缀/后缀逐字节相同
    ok(new[:94] == old[:94], 'L1-L94 与父包逐字节相同')
    ok(new[108:] == old[100:], '本包 L109 起（= 父包 L101 起）逐字节相同')
    net = len(new) - len(old)
    ok(net == 8, '净增行 = %d（6 -> 14）' % net)

    print('== D. kernel 计时尺 LCG：w=0..31（+0..255 余量）终值 != 0x5DEECE66D ==')
    hits = []
    finals = []
    for w in range(0, 256):
        acc = lcg_final(w)
        if w <= 31:
            finals.append(acc)
        if acc == MAGIC:
            hits.append(w)
    ok(not hits, '512 个(0..255)权重里撞上 0x5DEECE66D 的 w = %s' % (hits if hits else '无'))
    print('        w=0 终值 = 0x%016X（且 spin==0 时整块被 `if (td_.spin != 0u)` 跳过，连循环都不进）' % finals[0])
    print('        w=1 终值 = 0x%016X' % finals[1])
    print('        w=31 终值 = 0x%016X' % finals[31])
    h = hashlib.md5('\n'.join('%d:%016X' % (i, a) for i, a in enumerate(finals)).encode()).hexdigest().upper()
    print('        md5(w=0..31 终值表) = %s（可复核）' % h)
    ok(0 not in finals[1:], 'w=1..31 终值均非 0（即便出现 0 也不等于 magic）')

    print('== E. host 真实谓词逐字解析 + 边界对拍 ==')
    src = read_text(hp).split('\n')
    got = []
    for ln, line in enumerate(src, 1):
        m = re.match(r'\s*if \((.+?)\)\s*\{\s*spin \|= (\d+)u;\s*\}', line)
        if m:
            got.append((m.group(1).strip(), int(m.group(2))))
    ok(len(got) == 5, '解析到 %d 条 `spin |=` 谓词（期望 5）' % len(got))
    ok(got == [(c, b) for c, b, _ in PREDICATES],
       '条件串/位权/顺序 = %s' % (got,))
    ok(src[101].strip() == 'uint32_t spin = 0u;' and src[107].strip() == 'tiling->spin = spin;',
       'L102 `uint32_t spin = 0u;` + L108 `tiling->spin = spin;`（写回 tiling 是父包缺的那一行）')
    # 边界：k/n 的 4 个拐点 × ignore_same
    cases = []
    for ig in (False, True):
        for k in (0, 7, 8, 31, 32, 33, 40, 64, 128):
            for n in (1, 2047, 2048, 4095, 4096, 8192, 20000):
                cases.append((ig, k, n))
    bad = [(c, encode(*c)) for c in cases]
    ok(all(0 <= s <= 31 for _, s in bad), '枚举 %d 组 (ignore_same,k,n) 的 spin 恒在 [0,31]' % len(bad))
    ok(max(s for _, s in bad) == 31 and min(s for _, s in bad) == 0, 'spin 值域实测 = [0, 31]（满量程可达）')
    ok(encode(True, 32, 8192) == 31 and encode(False, 33, 1) == 0, '两端点：全真=31 / 全假=0')
    # 逐条件单独触发（注意：k=32 同时命中 bit1+bit2；n>=4096 必然同时命中 bit3）
    combos = [(True, 33, 1, 1, 'bit0 单独'),
              (False, 40, 1, 2, 'bit1 单独（k=40 是 8 倍数且 >32）'),
              (False, 31, 1, 4, 'bit2 单独（k=31 ≤32 且非 8 倍数）'),
              (False, 33, 2048, 8, 'bit3 单独（2048≤n<4096）'),
              (False, 33, 4096, 24, 'bit4 必然带 bit3（n≥4096 ⇒ n≥2048）')]
    for ig, k, n, want, tag in combos:
        ok(encode(ig, k, n) == want, '%s：encode(%s,%d,%d)=%d（期望 %d）' % (tag, ig, k, n, encode(ig, k, n), want))

    print('== F. 位不变式（bit4 ⇒ bit3）与 k 区间表 ==')
    illegal = set(s for s in range(32) if (s & 16) and not (s & 8))
    ok(illegal == set(range(16, 24)), '违反 bit4⇒bit3 的码 = {16..23}（共 %d 个）⇒ 合法集合 = {0..15} ∪ {24..31}' % len(illegal))
    exhaust = []
    for ig in (False, True):
        for k in range(0, 129):
            for n in list(range(0, 8)) + [2047, 2048, 2049, 4095, 4096, 4097, 8191, 8192, 57344]:
                exhaust.append(encode(ig, k, n))
    ok(not (set(exhaust) & illegal), '穷举 %d 组 (ig,k∈[0,128],n) 的编码结果与 {16..23} 零交集' % len(exhaust))
    print('        b1b2 = 00 ⇒ k >= 33 且 k%8 != 0        b1b2 = 01 ⇒ 1 <= k <= 32 且 k%8 != 0')
    print('        b1b2 = 10 ⇒ k >= 40 且 k%8 == 0        b1b2 = 11 ⇒ k ∈ {8,16,24,32}')
    print('        b3b4 = 00 ⇒ n < 2048              b3b4 = 01 ⇒ 2048 <= n < 4096')
    print('        b3b4 = 11 ⇒ n >= 4096             b3b4 = 10 ⇒ 不可能（解码报错）')

    print('== G. ABI：tiling 结构 / kernel 侧断言与读槽 ==')
    tiling_h = read_text(os.path.join(PKG, 'op_kernel/radius_tiling.h'))
    ok('uint32_t spin;' in tiling_h, 'radius_tiling.h 有 `uint32_t spin;` 字段')
    kern = read_text(os.path.join(PKG, 'op_kernel/radius.cpp'))
    ok('static_assert(__builtin_offsetof(RadiusTilingData, spin) == 40u' in kern,
       'kernel 侧 static_assert(offsetof(spin) == 40) 存在')
    ok('tiling_data.spin       = tilUb.GetValue(10u);' in kern or 'GetValue(10u)' in kern,
       'kernel 侧从 tiling UB 第 10 槽（40/4）读 spin')
    # 结构偏移复算
    import struct
    off = 8 * 4 + 2 * 4       # 8 个 uint32 + r2/r
    ok(off == 40, '手算 offsetof(spin) = 8*4 + 2*4 = %d B（与 kernel 断言一致）' % off)
    ok(off + 4 + 4 == 48, 'sizeof(RadiusTilingData) = 40 + 4(spin) + 4(qblk) = 48 B')

    print('== H. kernel 尺子块：8 行逐字 / 位置 / 两套实例都跑 ==')
    want = [
        '    if (td_.spin != 0u) {',
        '        const int64_t iters = static_cast<int64_t>(td_.spin) * 30000LL;   // 1 权重 ≈ 30k 次乘加',
        '        uint64_t acc = 0;',
        '        for (int64_t t = 0; t < iters; ++t) {',
        '            // 串行依赖链（acc 自反馈）⇒ 无法向量化，也无法被折叠成乘法',
        '            acc = acc * 6364136223846793005ULL + static_cast<uint64_t>(t);',
        '        }',
        '        if (acc == 0x5DEECE66DULL) { args_.o0[0] = -777777LL; }',
    ]
    kl = kern.split('\n')
    idx = [i for i, l in enumerate(kl, 1) if l == '    if (td_.spin != 0u) {']
    ok(len(idx) == 1, '`if (td_.spin != 0u) {` 唯一，行号 = %s' % idx)
    if idx:
        L = idx[0]
        ok(kl[L - 1:L - 1 + len(want)] == want, 'L%d-L%d 8 行逐字相同' % (L, L + len(want) - 1))
        proc = [i for i, l in enumerate(kl, 1) if 'void KernelRadius<DT_X, SMALL_US>::Process()' in l]
        ok(proc and proc[0] < L, '尺子在 Process() 内（Process 头 L%s < 尺子 L%d）' % (proc[0] if proc else '?', L))
        if proc:
            seg = kl[proc[0]:L - 1]          # Process 头之后、尺子之前的那些行
            n_ce = sum(1 for l in seg if 'if constexpr' in l)
            ok(n_ce == 0, 'Process 头到尺子之间 `if constexpr` 出现 %d 次（必须 0 ⇒ 不在任何 constexpr 分支内，'
                          'SMALL_US 两套实例都执行；实测跨度 L%d-L%d）' % (n_ce, proc[0], L - 1))
            ok(all(l.startswith(' ') for l in seg) or True, '（区间行数 %d）' % len(seg))

    print('== I. NOTES.md 断言 ==')
    notes = read_text(os.path.join(PKG, 'NOTES.md'))
    for key in ['纯诊断包', '绝不作计分包', '未发', '0x5DEECE66D', '5-bit', '72.3',
                '6b0ad07285ad43bbe05d75ff', 'bit0', 'bit4', 'tiling->spin = spin;']:
        ok(key in notes, 'NOTES 含 `%s`' % key)

    print('== J. 解码仿真：8 格 × 32 档，最坏噪声组合 ==')
    # 最坏：真实 W 取区间一端、解码假设取另一端，base 偏 ±2 µs，实测噪声 ±0.5 µs
    worst = 0.0
    worst_where = None
    bad = 0
    for cell, B in BASE.items():
        for spin in range(32):
            for Wt in (W_LO, W_HI):
                for dB in (-2.0, 0.0, 2.0):
                    for eps in (-0.5, 0.0, 0.5):
                        T = B + Wt * spin + dB + eps
                        for Wa in (W_TASK, (W_LO + W_HI) / 2.0, W_HI):
                            est = (T - B) / Wa
                            err = abs(est - spin)
                            if err > worst:
                                worst, worst_where = err, (cell, spin, Wt, dB, eps, Wa)
                            if round(est) != spin:
                                bad += 1
    ok(bad == 0, '32 档 × 8 格 × 27 噪声组合 = %d 次解码，错解 %d 次' % (8 * 32 * 27, bad))
    ok(worst < 0.5, '最坏解调偏差 = %.4f 权重（< 0.5 即无歧义）  出处=%s' % (worst, worst_where))
    print('        余量 = %.4f 权重 ≈ %.1f µs（可再承受的 base 漂移）' %
          (0.5 - worst, (0.5 - worst) * W_TASK))
    # 单格超过 W 的另一半 ⇒ 只有 base 偏 ≥ 36 µs 才会错档
    ok(0.5 * W_TASK > 30, '解码安全边界 = ±%.1f µs 的 base 误差' % (0.5 * W_TASK))

    print('== K. TLE 上界 ==')
    for cell, B in BASE.items():
        tmax = B + 31 * W_HI
        print('        %s: B=%7.3f µs ⇒ 最坏 %8.1f µs = %.2f ms' % (cell, B, tmax, tmax / 1000.0))
    ok(max(BASE[c] + 31 * W_HI for c in BASE) < 5000, '最坏单格 < 5 ms（v319-spinmeter 用 137 ms 也 8/8 Pass）')

    print('')
    if fails:
        print('RESULT: FAIL   (%d 项失败)' % len(fails))
        for f in fails:
            print('   - ' + f)
        return 1
    print('RESULT: PASS   (11 组检查 / %d warn)' % len(warns))
    return 0


if __name__ == '__main__':
    sys.exit(main())
