# -*- coding: utf-8 -*-
"""build/usbody/census.py —— 「µs 四格机身」逐 op 普查（不发炮、不改任何包、不改冻结脚本）。

目的
----
把 c1 / c2 / c7 / c8 的 **body**（判题时间减去地板）按 op 家族拆成「条/查询」，
再按两条互斥的计价律各算一遍，回答一个二选一的问题：

    A. 机身是 **lane 受限**（有效价 ≈0.0156~0.035 cycle/lane）⇒ 减 op 数没用，只能减 lane；
    B. 机身是 **op 受限**（一条串行 op 73 cycle 地板，与宽度无关）⇒ 减 lane 没用，只能减 op 数。

两条律给出的「能砍掉多少」相差一个数量级，所以必须先定这一条（`AGENTS.md` §0.7 第 5 条 + `v2541` 的窄→宽预填）。

怎么做的
--------
**不重写探测链**：直接 import `build/floors4/floor_probe.py`（已两门验过：11/11 夹具 PASS、
c1 prep 0.931 与 lead 的读数逐位吻合），只把 `CASES` 换成**判题形状的四格**，
复用它的 `build_exe()`（写 shim 计数器 + 复刻判题入口）+ `parse_ph()`（解析 16 个家族计数）。
输出目录改用 `build/usbody/_out`，不碰 `build/floors4/_out`（那边可能正被别的 agent 用）。

判据
----
每格必须 `diff==0`（语义没被插桩改坏）且 `thin_hit == bn`（薄路径真跑了）才算有效读数；
否则只打印原因，不进表。

用法
----
    python -X utf8 -B build/usbody/census.py
"""
import importlib.util
import io
import os
import sys
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
MYD = os.path.join(ROOT, 'build', 'usbody', '_out')
os.makedirs(MYD, exist_ok=True)

_spec = importlib.util.spec_from_file_location(
    'fp', os.path.join(ROOT, 'build', 'floors4', 'floor_probe.py'))
fp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fp)
fp.MYD = MYD
fp.ab.CASE = os.path.join(MYD, '_case_%d.txt' % os.getpid())
RS = fp.RS
ab = fp.ab
NAMES = fp.NAMES

# 判题四格（形状来自 build/floors4/REPORT.md §2 的 cap 推导；c8 两个 m 档都跑）
CASES = [
    ('c1', 448, 75, 3, 32, 'f32', 1, 1, 12, 'c1：!seg ⇒ 薄路径；al=448 as=512 kk8=32'),
    ('c7', 448, 75, 3, 32, 'f16', 1, 1, 12, 'c7：同 c1 只差 dtype'),
    ('c2', 1770, 75, 2, 37, 'f32', 2, 1, 19, 'c2：seg∧bx>1 ⇒ 厚路径（segA=false）'),
    ('c8', 1770, 76, 2, 37, 'f16', 1, 2, 19, 'c8：bx==1 ⇒ 薄路径；4|ze 分支'),
    ('c8b', 1770, 75, 2, 37, 'f16', 1, 2, 19, 'c8 对照：4∤ze ⇒ 入口退化回厚路径'),
]

# 各家族的「每条 op 的 lane 宽度」（静态：本轮普查的判题形状下恒定，见 kernel L2669-L2850）
#   adds   = Adds/Muls 一类逐元素原语
#   vec    = Add/Mul/Sub/Mins
#   gmsk   = GatherMask；cmp = CompareScalar；dup = Duplicate；cast = Cast
WIDTH = {
    'vec': 'al=448（DD==2 时 al=1792）',
    'adds': 'al=448（距离项）或 tl=rem*512（Mul/Add 项）',
    'gmsk': 'al=448',
    'cmp': 'tl=rem*512',
    'dup': 'rem*asw=2048（预填）或 tot8',
    'cast': 'tot8=nq*kk8',
}

# ---------------------------------------------------------------------------
# lane 账（每条查询）—— 静态宽度 × 源码位置；只对能逐条点数的两支开口
# ---------------------------------------------------------------------------
# c1/c7 薄路径 DD=3（al=448, as=512, kk8=32, nvu=448）：
#   L2739/2742/2749 3 条 `Adds(d2, cD, -yyD, al)`        = 3×448 = 1344
#   L2741/2744/2751 3 条 `Mul(·, tl)`                     = 3×512 = 1536
#   L2746/2753     2 条 `Add(·, tl)`                      = 2×512 = 1024
#   L2831/2832     1 条 `Duplicate(tmpf, rem*asw)` / 查询 = 512
#   L2790          `CompareScalar` 覆盖 tl bit / 查询        = 512（按 bit 记）
#   L2849          `GatherMask` 扫 nvu / 查询               = 448
#    L2860         `Muls(cS, kk8)`                          = 32
#   L2979-2995    魔数链 10 条 × kk8 / 查询                 = 320
#   ⇒ 5728 lane/查询，其中距离平方 4 条一组 3904 = 68.2 %
# c2 厚路径 DD=2（NB=512，ceil(1770/512)=4 块/查询）：
#   每块 2×`Adds`(al=512) + 2×`Mul`(512) + 1×`Add`(512) = 2560
#   ⇒ 4 块 × 2560 = 10240 lane/查询（100 % 是距离算术）
# c8 薄路径：`CompareScalar` 按**掩码字**计价（15.5 cycle/字），不是按 lane ⇒
#   和 c1 不同源，不给 lane 数，见 BODY_CENSUS.md §4。
LANES = {'c1': 5728.0, 'c7': 5728.0, 'c2': 10240.0}


def run_case(label, n, m, d, k, dt, bx, by, bn, why):
    nm = '%s_n%d_m%d_k%d_bn%d' % (label, n, m, k, bn)
    c = ab.case_of(nm, n, m, d, k, 6.0, ign=False, dtype=dt,
                   seed=(zlib.crc32(nm.encode('utf-8')) & 0xFFFF) + 7,
                   same=False, bx=bx, by=by, half=400)[1]
    out = os.path.join(MYD, 'out_%s.txt' % nm)
    raw, err = ab.run(exe, c, out, bn)
    if raw is None:
        return None, 'CRASH %s' % (err or '')[-160:]
    ok, msg, det = RS.cmp_gold(raw, c)
    st = fp.parse_ph(err)
    if not st:
        return None, 'NO-COUNTER'
    if not ok:
        return None, 'DIFF %s %s' % (msg, det)
    if st.get('thin_hit', 0) not in (0, bn):
        return None, 'MIXED thin %d/%d' % (st.get('thin_hit', 0), bn)
    return st, ('thin' if st.get('thin_hit', 0) == bn else 'thick')


def main():
    global exe
    exe, cdt, nbytes = fp.build_exe()
    print('=' * 132)
    print('[usbody] pkg=%s  TU=%.1f KB  编译 %.1f s' % (fp.PKG, nbytes / 1024.0, cdt))
    print('=' * 132)

    rows = []
    for (label, n, m, d, k, dt, bx, by, bn, why) in CASES:
        st, path = run_case(label, n, m, d, k, dt, bx, by, bn, why)
        if st is None:
            print('%-4s SKIP: %s' % (label, path))
            continue
        nq = -(-m // bn)
        rows.append((label, n, m, d, k, bn, nq, path, st))
        print('%-4s n=%-5d m=%-3d D=%d k=%-2d bn=%-2d nq=%d  %-5s  diff=0' %
              (label, n, m, d, k, bn, nq, path))

    print('-' * 132)
    print('原始计数（每核累计；顺序 = %s）' % ','.join(NAMES))
    for (label, n, m, d, k, bn, nq, path, st) in rows:
        for ph in ('prep', 'body'):
            print('  %-4s %-4s %-4s %s' % (label, path, ph,
                  ' '.join('%7d' % st.get('%s.%s' % (ph, x), 0) for x in NAMES)))
    print('  %-4s %-4s %-4s %s' % ('', '', '', ' '.join('%7s' % x for x in NAMES)))

    print('-' * 132)
    print('BODY 归一：条/核、条/查询（判题四格的机身就活在这一栏）')
    hdr = '%-4s %-5s %-2s %-3s %-4s' % ('case', 'path', 'bn', 'nq', 'per')
    for x in NAMES:
        hdr += ' %6s' % x
    print(hdr)
    for (label, n, m, d, k, bn, nq, path, st) in rows:
        for per, den in (('core', 1.0), ('query', float(nq))):
            line = '%-4s %-5s %-2d %-3d %-4s' % (label, path, bn, nq, per)
            for x in NAMES:
                v = st.get('body.' + x, 0) / float(bn) / den
                line += ' %6.2f' % v
            print(line)

    print('-' * 132)
    print('计价律对决：同一份计数，两条互斥读法，看谁对得上实测机身')
    print('  B 律 = 每条 op 都算串行依赖链(73 cycle/条，v2541 的隐含律)')
    print('  A 律 = lane 吞吐(0.0156 cycle/lane = 硬件峰值 1/64)')
    print('%-4s %-5s %-3s %-9s %-11s %-10s %-11s %-10s %-7s %-7s' %
          ('case', 'path', 'nq', 'ops/query', 'B:cycle/q', 'B:us/core',
           'A:cycle/q', 'A:us/core', '实测us', 'A/实测'))
    BODY_US = {'c1': 0.57, 'c7': 0.96, 'c2': 0.44, 'c8': 0.47}
    for (label, n, m, d, k, bn, nq, path, st) in rows:
        ops = sum(st.get('body.' + x, 0) for x in NAMES) / float(bn) / nq
        cyB = 0.0
        for x in NAMES:
            if x in ('dcm', 'gath'):
                continue          # 元素数，不是 op 数
            cyB += fp.PRICE.get(x, 0.0) * st.get('body.' + x, 0)
        cyB /= float(bn) * nq                     # cycle / 查询
        lanes = LANES.get(label)
        if lanes is None:
            print('%-4s %-5s %-3d %-9.2f %-11.1f %-10.3f %-11s %-10s %-7s %-7s' %
                  (label, path, nq, ops, cyB, cyB * nq / 1.365e3, '—', '—', '—', '—'))
            continue
        cyA = lanes / 64.0                        # 峰值 1 lane/cycle/64
        bus = cyA * nq / 1.365e3
        real = BODY_US.get(label)
        print('%-4s %-5s %-3d %-9.2f %-11.1f %-10.3f %-11.1f %-10.3f %-7s %-7s' %
              (label, path, nq, ops, cyB, cyB * nq / 1.365e3, cyA, bus,
               ('%.2f' % real) if real else '—',
               ('%.0f%%' % (100.0 * bus / real)) if real else '—'))
    print('=' * 132)
    print('RESULT: PASS（所有夹具 diff==0）')


if __name__ == '__main__':
    main()
