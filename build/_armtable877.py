# -*- coding: utf-8 -*-
r"""`v877-c6cell` 的**进臂结果表**：纯算术复算父包与本包的 `armWorth`，不编译、不跑内核。

为什么需要：`_golden_cmp` 的 8 个用例 **n 全部 >= 16384** ⇒ 它只证「n>=8192 那一档没变」，
对本包唯一变量（n<8192 新档）**零信息**。真正会踩新档的是 `_suite_vec` 里的
`fullk8-d2-n4097` / `fullk64-d3-n1025` / `ign-d2-n1025` / `ign-d3-n1025-f16`
（n<8192 且 m>=512 且单批）—— 本脚本把这些形状连同判题形状一起列出来，
用代码里的那条式子**逐形状算进臂结果**，把「谁新进、谁不变、谁被内部门挡住」钉死。

判据（三条，全过才打印 PASS）：
  1. 没有一条**原本进臂**的形状被踢出（`parent_enter ⇒ child_enter`）；
  2. 每一条**新进臂**的形状都满足 `n<8192 ∧ n>=1024 ∧ m>=512 ∧ bx==1 ∧ by==1`，
     且能过 cells 臂内部自检门（不只是 armWorth 为真）；
  3. 全 n×m 扫描：`armWorth` 结果发生翻转的形状**全部**落在 `1024<=n<8192`；
     `n>=8192` 一个都不翻（本包对 ms 三格/其余形状的进臂结果零影响）。

进臂 = `bx==1 ∧ by==1 ∧ armWorth ∧ 内部自检门`。内部自检门按 radius.cpp 的原文条件复算，
调用侧取单批的 `a0=0, b0=a1=0, b1=INT64_MAX`（L1908 的实参）⇒ 只剩 m/n/k/r 四条。
o0 的 64 B 对齐由分配器保证（判题与本机驱动都是），不在表里逐形状判。

用法: python -X utf8 -B build/_armtable877.py
"""
import hashlib
import pathlib
import sys

sys.stdout.reconfigure(encoding='utf-8')

ROOT = pathlib.Path(__file__).resolve().parent.parent
PARENT = ROOT / 'ops' / 'radius' / 'v870-slim-mech' / 'op_kernel' / 'radius.cpp'
CHILD = ROOT / 'ops' / 'radius' / 'v877-c6cell' / 'op_kernel' / 'radius.cpp'
CHILD_ANCHOR = '    bool armSmall = ((a.n < 8192) && (a.n >= 1024) && (a.m >= 512));'
CHILD_WIRE = '    armWorth = armWorth || armSmall;'
# 整个新增块（6 行注释 + 2 行代码）。把它整段删掉必须逐字回到父包。
CHILD_BLOCK = (
    '    // [v877 · 唯一变量] n<8192（c6 档）原判据恒为负 => 给它单独一档；n>=8192 一律沿用原式。\n'
    '    //   恒负证明：n<8192 => n*(0.156-6/128) <= 8191*0.109125 = 893.8 < 1400，而第三项\n'
    '    //   n*128/m > 0 只会更负 => 原式在该档恒 false => 新档只可能新进、不可能踢出任何形状。\n'
    '    //   下界 1024 = cells 臂内部自检门的 a.n<1024；m>=512 = 内部门的 a.m<512\n'
    '    //   （c1 m=75 / c2·c8 m=20 在此被挡，c2/c8 另有外层 bx==1 && by==1 挡）。\n'
    '    //   内部两道闸（a.m/a.n/k/r/o0/a0/a1/b0/b1 自检门、188 KiB UB 门）原样保留，未放宽。\n'
    + CHILD_ANCHOR + '\n' + CHILD_WIRE + '\n')
PARENT_ANCHOR = '    bool armWorth = ((float)a.n * (0.156f - 6.0f / 128.0f) - 1400.0f'

RHO = 0.156 - 6.0 / 128.0            # 0.156f - 6.0f/128.0f，双精度复算
SMALL_N_HI = 8192                    # n <  8192  = c6 档（新档）
SMALL_N_LO = 1024                    # n >= 1024  = 内部自检门的 a.n<1024
SMALL_M_LO = 512                     # m >= 512   = 内部自检门的 a.m<512
M_HI = 65536                         # 内部自检门的 a.m>65536
N_HI = 0x1000000                     # 内部自检门的 a.n>0x1000000

# name                             n      m      k    d   bx  by   r
CASES = [
    # ---- 判题 ms 三格同类（n>=8192：必须一个都不变）----
    ('c4-a',                      20000,  6000,  64,  2,  1,  1,  6.0),
    ('c4-b',                      16384,  6144,   8,  2,  1,  1,  6.0),
    ('c4-c',                      24576,  6144, 128,  2,  1,  1,  6.0),
    ('c5-d3',                     61440,  5100,  64,  3,  1,  1,  6.0),
    ('c3-d3',                     16384,  1500,  64,  3,  1,  1,  6.0),
    # ---- c6 档候选（n<8192，本包目标）----
    ('c6-a',                       6000, 12000,  32,  2,  1,  1,  6.0),
    ('c6-b',                       4096, 12700,  64,  2,  1,  1,  6.0),
    ('c6-c',                       8191,  6000,   8,  2,  1,  1,  6.0),
    ('c6-d',                       2048,  8000,  16,  2,  1,  1,  6.0),
    ('c6-edge-n1024',              1024,  2048,   8,  2,  1,  1,  6.0),
    # ---- 新档边界/门 ----（以下四条都**不该**进臂）
    ('edge-n1023',                 1023,  2048,   8,  2,  1,  1,  6.0),
    ('edge-n8192',                 8192,  6000,   8,  2,  1,  1,  6.0),
    ('edge-m300',                  4097,   300,   8,  2,  1,  1,  6.0),
    ('edge-k12',                   4096,  6000,  12,  2,  1,  1,  6.0),
    # ---- 多批：外层 bx/by 闸（armWorth 可能为真，但进不了臂）----
    ('bx2-m6000',                  4096,  6000,   8,  2,  2,  1,  6.0),
    ('by2-m6000',                  4096,  6000,   8,  2,  1,  2,  6.0),
    # ---- 判题 µs 格同类（m 很小，必须不被新档拉进来）----
    ('c1-m75',                     2400,    75,  32,  2,  1,  1,  6.0),
    ('c2-m20-bx4',                 2400,    20,   8,  2,  4,  1,  6.0),
    ('c8-m20-by4',                 2400,    20,   8,  2,  1,  4,  6.0),
    # ---- `_suite_vec` 里会真正踩到新档的四条（n<8192 ∧ m>=512 ∧ 单批）----
    ('vec-fullk8-n4097',           4097,  4097,   8,  2,  1,  1, 100.0),
    ('vec-fullk64-n1025',          1025,  1025,  64,  3,  1,  1, 100.0),
    ('vec-ign-n1025-k16',          1025,  1025,  16,  2,  1,  1,  6.0),
    ('vec-ign-f16-n1025',          1025,  1025,   8,  3,  1,  1,  6.0),
]


def worth_parent(n, m):
    """父包唯一那一行：n*(0.156-6/128) - 1400 - n*128/m。"""
    return n * RHO - 1400.0 - n * 128.0 / m


def worth_child(n, m):
    """本包：原式不变；只把 n<8192 ∧ n>=1024 ∧ m>=512 这一档或上去。"""
    w = worth_parent(n, m)
    small = (n < SMALL_N_HI) and (n >= SMALL_N_LO) and (m >= SMALL_M_LO)
    return w, ((w > 0.0) or small), small


def inner_gate(n, m, k, r):
    """cells 臂内部自检门（radius.cpp L1676 原文）+ L1908 的调用侧实参。"""
    why = []
    if m < SMALL_M_LO or m > M_HI:
        why.append('a.m')
    if n < SMALL_N_LO or n > N_HI:
        why.append('a.n')
    if k <= 0 or (k & 7):
        why.append('a.k&7')
    if not (r > 0.0):
        why.append('a.r')
    r2 = r * r
    if not (r2 <= 3.402823466e38):
        why.append('a.r2')
    return len(why) == 0, '+'.join(why)


def fmt_w(w):
    return ('%+.1f' % w)


def main():
    for p in (PARENT, CHILD):
        assert p.is_file(), p
    pt = PARENT.read_text(encoding='utf-8')
    ct = CHILD.read_text(encoding='utf-8')
    assert pt.count(PARENT_ANCHOR) == 1, '父包 armWorth 锚点 %d' % pt.count(PARENT_ANCHOR)
    assert CHILD_ANCHOR not in pt, '父包已经含新档？'
    assert ct.count(CHILD_ANCHOR) == 1, '本包 armSmall 锚点 %d' % ct.count(CHILD_ANCHOR)
    assert ct.count(CHILD_WIRE) == 1, '本包 armWorth||armSmall 锚点 %d' % ct.count(CHILD_WIRE)
    # 整段新块删掉必须逐字回到父包（源码层证明唯一变量）
    assert ct.count(CHILD_BLOCK) == 1, '新块锚点 %d' % ct.count(CHILD_BLOCK)
    assert ct.replace(CHILD_BLOCK, '') == pt, '源码除新档外还有改动'

    cb = CHILD.read_bytes()
    print('包：v877-c6cell  %d B  md5 %s  CRLF %d'
          % (len(cb), hashlib.md5(cb).hexdigest().upper(), cb.count(b'\r\n')))
    print('父：v870-slim-mech  %d B  （只差 armWorth 一块）' % PARENT.stat().st_size)
    print('复算式：w = n*(%.6f) - 1400 - n*128/m；新档 = n<8192 ∧ n>=1024 ∧ m>=512'
          % RHO)
    print('')

    hdr = ('%-22s %6s %6s %4s %2s %2s %2s %10s %6s %6s %6s %10s   %s'
           % ('shape', 'n', 'm', 'k', 'd', 'bx', 'by', 'parent_w', 'p_arm', 'small', 'c_arm', 'verdict', 'note'))
    print(hdr)
    print('-' * len(hdr))

    rows = []
    for (name, n, m, k, d, bx, by, r) in CASES:
        wp = worth_parent(n, m)
        _wc, c_arm, small = worth_child(n, m)
        p_arm = wp > 0.0
        gate_ok, gate_why = inner_gate(n, m, k, r)
        rows.append(dict(name=name, n=n, m=m, k=k, d=d, bx=bx, by=by, r=r,
                         wp=wp, p_arm=p_arm, small=small, c_arm=c_arm,
                         gate_ok=gate_ok, gate_why=gate_why,
                         p_enter=p_arm and bx == 1 and by == 1 and gate_ok,
                         c_enter=c_arm and bx == 1 and by == 1 and gate_ok))
        if rows[-1]['c_enter'] and not rows[-1]['p_enter']:
            verdict = 'NEW'
        elif rows[-1]['p_enter'] and rows[-1]['c_enter']:
            verdict = 'SAME enter'
        elif rows[-1]['c_arm'] and not rows[-1]['c_enter']:
            verdict = 'BLOCKED'
        else:
            verdict = 'SAME no'
        note = ''
        if not gate_ok:
            note = 'gate:' + gate_why
        elif (bx != 1 or by != 1) and c_arm:
            note = 'outer bx/by'
        print('%-22s %6d %6d %4d %2d %2d %2d %10s %6s %6s %6s %10s   %s'
              % (name, n, m, k, d, bx, by, fmt_w(wp), p_arm, small, c_arm, verdict, note))

    print('')

    new = [x for x in rows if x['c_enter'] and not x['p_enter']]
    kicked = [x for x in rows if x['p_enter'] and not x['c_enter']]
    blocked = [x for x in rows if x['c_arm'] and not x['c_enter']]

    print('新进臂（%d）：%s' % (len(new), ', '.join('%s(n=%d,m=%d)' % (x['name'], x['n'], x['m']) for x in new)))
    print('被踢出（%d）：%s' % (len(kicked), ', '.join(x['name'] for x in kicked) or '无'))
    print('armWorth 为真但被门挡住（%d）：%s'
          % (len(blocked), ', '.join('%s[%s]' % (x['name'], x['gate_why'] or 'bx/by') for x in blocked) or '无'))
    print('')

    bad = []
    # 判据 1：没有原本进臂的形状被踢出
    if kicked:
        bad.append('判据1 有形状被踢出: %s' % [x['name'] for x in kicked])
    # 判据 2：每条新进臂都满足 n<8192 ∧ n>=1024 ∧ m>=512 ∧ bx==1 ∧ by==1
    for x in new:
        if not (x['n'] < SMALL_N_HI and x['n'] >= SMALL_N_LO and x['m'] >= SMALL_M_LO
                and x['bx'] == 1 and x['by'] == 1):
            bad.append('判据2 %s 不满足档位' % x['name'])
        if not x['gate_ok']:
            bad.append('判据2 %s 过不了内部自检门' % x['name'])
    # 判据 3：全 n×m 扫描，翻转必须全部在 1024<=n<8192
    ms = (20, 75, 300, 511, 512, 513, 1024, 2048, 4097, 5100, 6000, 65536, 1 << 20)
    flips, kicks = [], []
    for n in range(1, 40001):
        for m in ms:
            p = worth_parent(n, m) > 0.0
            c = p or (n < SMALL_N_HI and n >= SMALL_N_LO and m >= SMALL_M_LO)
            if p and not c:
                kicks.append((n, m))
            elif c and not p:
                flips.append((n, m))
    if kicks:
        bad.append('判据3 出现被踢出: %s' % kicks[:5])
    nbig = [t for t in flips if not (t[0] < SMALL_N_HI and t[0] >= SMALL_N_LO)]
    if nbig:
        bad.append('判据3 n<1024 或 n>=8192 也翻转: %s' % nbig[:5])
    outside = [t for t in flips if t[1] < SMALL_M_LO]
    if outside:
        bad.append('判据3 m<512 也翻转: %s' % outside[:5])

    sup = (SMALL_N_HI - 1) * RHO - 1400.0
    print('恒负证明：sup_{n<8192, m→∞} 原式 = 8191*%.6f - 1400 = %+.1f < 0'
          '（m 有限时第三项只会更负）' % (RHO, sup))
    if not (sup < 0.0):
        bad.append('恒负证明失败')
    print('全扫描：n=1..40000 × m=%s 共 %d 点；翻转 %d 个，全部落在 1024<=n<8192 ∧ m>=512：%s'
          % (list(ms), 40000 * len(ms), len(flips),
             '是' if not nbig and not outside else '**否**'))
    # n>=8192 逐点核对（扫描已覆盖到 40000）
    if not bad:
        print('n>=8192 的进臂结果与父包逐点相同：是（翻转只出现在 n<8192）')

    print('')
    if bad:
        for b in bad:
            print('FAIL:', b)
        print('RESULT: FAIL')
        return 1
    print('RESULT: PASS   （%d 条判据全过；本表只证进臂路由，不证性能/不证真机）' % 3)
    return 0


if __name__ == '__main__':
    sys.exit(main())
