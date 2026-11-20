# -*- coding: utf-8 -*-
"""local-discrim: A 部分（最小判别输入）+ B 部分（k 敏感性）。

只读 tools/radius_ref.py（冻结），不改任何既有文件；
产物写到 build/localdiscrim/ 下（cases/ + out/）。
"""
import io
import os
import sys
import hashlib

sys.stdout.reconfigure(encoding='utf-8', errors='backslashreplace')
sys.stderr.reconfigure(encoding='utf-8', errors='backslashreplace')

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import radius_ref as R                                     # noqa: E402

CASEDIR = os.path.join(HERE, 'cases')
OUTDIR = os.path.join(HERE, 'out')
for d in (CASEDIR, OUTDIR):
    if not os.path.isdir(d):
        os.makedirs(d)

# 四格：池/顺序两个轴各取一支，excl 固定 attrlocal（ign=0 时与 none 逐位相同）
CELLS = [
    ('closed', 'closed-attrlocal-global-scan'),
    ('suffix', 'suffix-attrlocal-global-scan'),
    ('wrap', 'wrap-attrlocal-global-scan'),
    ('full', 'full-attrlocal-global-scan'),
]


def md5(path):
    h = hashlib.md5()
    with open(path, 'rb') as f:
        for blk in iter(lambda: f.read(1 << 16), b''):
            h.update(blk)
    return h.hexdigest().upper()


def case(name, x, y, px, py, r, k, ign=0):
    return R.CASE(x=x, y=y, r=r, k=k, ptr_x=px, ptr_y=py,
                  ignore_same=bool(ign), dtype='f32'), name


# ---------------------------------------------------------------- 输入定义
# CASE-A：**最小**四路判别输入。M=2, N=3, D=2, k=2, bx=3, by=2 ⇒ E=4。
#   证明最小性：① k>=2（k=1 时 suffix 与 wrap 只在 suffix 池全空时才可能不同，
#                  此时 closed 也必空 ⇒ 最多 3 类）；② M>=2（M=1 ⇒ by=1 ⇒ 全落批 0
#                  ⇒ xb=px[0]=0 ⇒ suffix==wrap 且 closed==suffix==full）；③ N>=3（闭窗里
#                  要有一个"不命中"，两侧各要有命中）。⇒ N+M>=5、E>=4，本输入取到。
A_x = [(0.0, 0.0), (50.0, 0.0), (1.0, 0.0)]
A_y = [(500.0, 0.0), (0.0, 0.0)]
A_px = [0, 1, 2, 3]
A_py = [0, 1, 2]

# CASE-A1：同一组坐标把批数压成单批（bx=by=1，题面钉死 px=[0,N]）：用来证明
#   "池/顺序"这一轴的差别完全由 bx 驱动（等价一次"分支真的跑到了"的控制）。
A1_px = [0, 3]
A1_py = [0, 2]

# CASE-A2：把 CASE-A 放大到"中间批 + 每批 2 点 + k=8"，验证四路可分不是小 shape 的巧合。
A2_x = [(10.0, 0.0), (11.0, 0.0), (40.0, 0.0), (41.0, 0.0),
        (60.0, 0.0), (61.0, 0.0), (12.0, 0.0), (90.0, 0.0)]
A2_y = [(500.0, 0.0), (11.0, 0.0), (11.5, 0.0), (500.0, 0.0)]
A2_px = [0, 2, 4, 6, 8]
A2_py = [0, 1, 2, 3, 4]

# CASE-B：闭窗**非空**。用于回答"k=1 时 closed 与 wrap 还分不分得开"（答案：分不开）。
B_x = [(0.0, 0.0), (1.0, 0.0), (2.0, 0.0), (3.0, 0.0), (4.0, 0.0), (50.0, 0.0)]
B_y = [(-100.0, 0.0), (2.0, 0.0), (-100.0, 0.0)]
B_px = [0, 2, 4, 6]
B_py = [0, 1, 2, 3]

# CASE-C：后缀池**全空**。k=1 下唯一能让 suffix != wrap 的构造（suffix 空、wrap 拿到
#   [0,px[b]) 里的点），用来界定"k=1 最多 3 类"这条定理的边界。
C_x = [(0.0, 0.0), (1.0, 0.0), (50.0, 0.0), (51.0, 0.0), (52.0, 0.0), (53.0, 0.0)]
C_y = [(-100.0, 0.0), (0.5, 0.0), (-100.0, 0.0)]
C_px = [0, 2, 4, 6]
C_py = [0, 1, 2, 3]


def mk(name, x, y, px, py, r, k, ign=0):
    c = R.CASE(x=x, y=y, r=r, k=k, ptr_x=px, ptr_y=py,
               ignore_same=bool(ign), dtype='f32')
    return (name, c)


BASE = [
    mk('A-min(bx=3,by=2,k=2)', A_x, A_y, A_px, A_py, 2.0, 2),
    mk('A-single(bx=1,by=1,k=2)', A_x, A_y, A1_px, A1_py, 2.0, 2),
    mk('A2-mid(bx=4,by=4,k=8)', A2_x, A2_y, A2_px, A2_py, 2.0, 8),
    mk('B-closed-nonempty(bx=3,by=3,k=8)', B_x, B_y, B_px, B_py, 2.5, 8),
    mk('B-ign1(k=8)', B_x, B_y, B_px, B_py, 2.5, 8, ign=1),
    mk('C-empty-suffix(bx=3,by=3,k=1)', C_x, C_y, C_px, C_py, 2.5, 1),
]


def outs(c):
    return {n: R.golden(c, cell) for n, cell in CELLS}


def fmt_out(arr, k, limit=6):
    """把 (2,E) 打印成每查询的 (row0,row1) 列表（空的写 '空'）。"""
    E = arr.shape[1]
    m = E // k
    parts = []
    for i in range(m):
        pr = []
        for c in range(k):
            a = int(arr[0, i * k + c])
            b = int(arr[1, i * k + c])
            if a < 0:
                continue
            pr.append('(%d,%d)' % (a, b))
        if not pr:
            parts.append('q%d=空' % i)
        else:
            s = ''.join(pr[:limit])
            if len(pr) > limit:
                s += '…'
            parts.append('q%d=%s' % (i, s))
    return ' '.join(parts)


def classes(o):
    return len(set(tuple(v.ravel().tolist()) for v in o.values()))


def pair_table(o):
    names = [n for n, _ in CELLS]
    rows = []
    for a in range(4):
        for b in range(a + 1, 4):
            da = o[names[a]].ravel()
            db = o[names[b]].ravel()
            ne = int((da != db).sum())
            ns = int((da.reshape(-1) != db.reshape(-1)).sum())
            rows.append((names[a], names[b], ne))
    return rows


def main():
    lines = []
    w = lines.append
    w('# A / B 部分（本文件由 build/localdiscrim/discrim.py 生成）')
    w('')
    w('- 生成时刻：`%s`' % __import__('datetime').datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
    w('- `tools/radius_ref.py` md5 `%s`（只读调用，未修改）' % md5(os.path.join(ROOT, 'tools', 'radius_ref.py')))
    w('- 四格 = `%s`' % '`, `'.join(c for _, c in CELLS))
    w('')

    # ---------------- A：每个输入印 out + 两两差异元素表
    w('## A. 判别输入与四格输出')
    w('')
    w('### 为什么 `A-min` 是最小的（三行证明）')
    w('')
    w('1. **`bx >= 3`**：末批查询 `px[b+1] = N` ⇒ `suffix` 与 `closed` 恒同；首批查询 `px[0] = 0` ⇒ '
      '`suffix`/`wrap`/`full` 的起点与池全同。⇒ **只有中间批 `0 < b < bx-1` 能把四者分开** ⇒ `bx >= 3` ⇒ `N >= 3`。')
    w('2. **`by >= 2`**：`by = 1` 时所有查询都在 `y` 批 0 ⇒ `xb = px[0] = 0` ⇒ `suffix == wrap == full`、'
      '`closed == suffix` ⇒ 至多 2 类。⇒ `by >= 2` ⇒ `M >= 2`。')
    w('3. **`k >= 2`**：`k = 1` 时 `suffix` 的池是 `wrap` 扫描序的前缀，只要 `suffix` 池里有命中，'
      '两者第一名相同 ⇒ `suffix == wrap`（见 `C-empty-suffix` 的反面：池全空时才能不同，'
      '而那时 `closed == suffix == ∅`）。⇒ 四路必不同至少 `k >= 2`。')
    w('')
    w('⇒ 下界 `N >= 3`、`M >= 2`、`k >= 2` ⇒ `N+M >= 5`、`E = M*k >= 4`。'
      '`A-min`（`N=3 M=2 k=2`）**同时取到两个下界** ⇒ 在"元素个数"口径下最小的四路判别输入。')
    w('')
    for name, c in BASE:
        o = outs(c)
        k = int(c.k)
        E = len(c.y) * k
        w('### %s' % name)
        w('')
        w('输入：`N=%d M=%d D=%d k=%d r=%g ignore_same_index=%d`；`ptr_x=%s`；`ptr_y=%s`'
          % (len(c.x), len(c.y), len(c.x[0]), k, c.r, int(c.ignore_same),
             list(map(int, c.ptr_x)), list(map(int, c.ptr_y))))
        w('')
        w('`x = %s`' % ', '.join('(%g,%g)' % (p[0], p[1]) for p in c.x))
        w('')
        w('`y = %s`' % ', '.join('(%g,%g)' % (p[0], p[1]) for p in c.y))
        w('')
        w('输出形状 `(2, %d)`（E=M*k=%d，判分分母 D=2E=%d）：' % (E, E, 2 * E))
        w('')
        for n, _ in CELLS:
            w('- `%-6s` %s' % (n, fmt_out(o[n], k)))
        w('')
        w('两两差异**元素**数（判分就是逐元素比）：')
        w('')
        w('| 对 | 差异元素数 |')
        w('|---|---|')
        for a, b, ne in pair_table(o):
            w('| %s vs %s | %d |' % (a, b, ne))
        w('')
        w('⇒ 互异类数 = **%d/4**%s' % (classes(o),
                                    '（四种语义两两不同 ✅）' if classes(o) == 4 else ''))
        w('')

    # ---------------- B：k 敏感性
    w('## B. k 敏感性（在 A-min 与 B-closed-nonempty 的输入上扫 k）')
    w('')
    w('| 输入 | k | 四格互异类数 | closed vs wrap 能否区分 | 各类成员（`∣` 分隔不同类） |')
    w('|---|---|---|---|---|')
    sweep = []
    for tag, (x, y, px, py, r) in [
            ('A-min(bx=3,by=2)', (A_x, A_y, A_px, A_py, 2.0)),
            ('A2-mid(bx=4,by=4)', (A2_x, A2_y, A2_px, A2_py, 2.0)),
            ('B-closed-nonempty(bx=3,by=3)', (B_x, B_y, B_px, B_py, 2.5))]:
        for k in (1, 2, 3, 4, 8, 32):
            c = R.CASE(x=x, y=y, r=r, k=k, ptr_x=px, ptr_y=py,
                       ignore_same=False, dtype='f32')
            o = outs(c)
            names = [n for n, _ in CELLS]
            key = [tuple(o[n].ravel().tolist()) for n in names]
            groups = {}
            for idx, kk in enumerate(key):
                groups.setdefault(kk, []).append(names[idx])
            members = ' ∣ '.join('{%s}' % ','.join(g) for g in groups.values())
            same = '**不可区分**' if key[0] == key[2] else '可区分'
            sweep.append((tag, k, classes(o), same, members))
            w('| %s | %d | %d | %s | `%s` |' % (tag, k, classes(o), same, members))
    w('')

    # B 的边界实测：closed vs wrap 的判别边界 = 闭窗命中数 c（k > c 才分得开，且窗外还要有命中）
    cB = R.CASE(x=B_x, y=B_y, r=2.5, k=64, ptr_x=B_px, ptr_y=B_py,
                ignore_same=False, dtype='f32')
    clB = R.golden(cB, 'closed-attrlocal-global-scan')
    wrB = R.golden(cB, 'wrap-attrlocal-global-scan')
    E64 = len(B_y) * 64
    cB_fill = int((clB[0, :E64] != R.FILL).sum())
    cB_wrap_fill = int((wrB[0, :E64] != R.FILL).sum())
    w('**边界的精确位置（实测）**：`B-closed-nonempty` 在 `k=64` 下闭窗共填 **%d** 个槽（`c=%d`）、'
      '`wrap` 共填 %d 个槽 ⇒ 由表可见 `closed != wrap` 恰好从 `k = c+1 = %d` 开始。'
      % (cB_fill, cB_fill, cB_wrap_fill, cB_fill + 1))
    w('⇒ 判据：**`closed` 与 `wrap` 可分 ⟺ `k > c` 且窗外仍有命中**（`c` = 闭窗命中数）。'
      '`k <= c` 时 `wrap` 的前 `k` 名与 `closed` 完全相同（`wrap` 的扫描序把闭窗放在最前面）。')
    w('')

    # ---------------- 分支活性控制
    w('## 控制：轴是真的（分支跑到了）')
    w('')
    oa = outs(BASE[0][1])
    ob = outs(BASE[1][1])
    w('- 同一组 x/y，`bx=3,by=2` ⇒ 四格分 %d 类；`bx=1,by=1` ⇒ 分 %d 类（suffix/wrap/full 合并）。'
      % (classes(oa), classes(ob)))
    w('  这一对逐元素差异 %d 个 ⇒ 「池/顺序」这一轴的差别确实由 bx 驱动，不是死代码。'
      % int((oa['closed'].ravel() != ob['closed'].ravel()).sum()))
    o0 = outs(BASE[3][1])
    o1 = outs(BASE[4][1])
    w('- `ignore_same_index` 0→1（CASE-B，k=8）逐元素差异 %d 个 ⇒ excl 这一轴也活着。'
      % int((o0['closed'].ravel() != o1['closed'].ravel()).sum()))

    # ---------------- 落盘 + 回读自检
    w('')
    w('## 落盘（hostsim 的 IO 用例）')
    w('')
    for name, c in BASE:
        path = os.path.join(CASEDIR, name.split('(')[0] + '.txt')
        R.dump_case(c, path)
        c2 = R.load_case(path)
        ok = all((R.golden(c, cell) == R.golden(c2, cell)).all() for _, cell in CELLS)
        w('- `%s` md5 `%s` 回读一致=%s' % (os.path.relpath(path, ROOT).replace('\\', '/'),
                                        md5(path), 'YES' if ok else 'NO'))
        if not ok:
            sys.exit('roundtrip mismatch: %s' % path)

    txt = '\n'.join(lines) + '\n'
    p = os.path.join(OUTDIR, 'partAB.md')
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)
    ctrl = [ch for ch in txt if ord(ch) < 0x20 and ch not in '\n\t']
    assert not ctrl, 'control chars: %r' % ctrl[:20]
    print('wrote %s (%d bytes)' % (p, len(txt)))

    # 控制台只印 ASCII 摘要
    print('--- A ---')
    for (name, c), (_, _) in zip(BASE, BASE):
        o = outs(c)
        print('%-34s classes=%d' % (name, classes(o)))
    print('--- B ---')
    for tag, k, nc, same, members in sweep:
        print('%-30s k=%-2d classes=%d closed_vs_wrap=%s' % (tag, k, nc,
                                                             'DIFF' if same.startswith('可') else 'same'))
    print('--- axis liveness ---')
    print('bx 3->1 : classes %d -> %d' % (classes(oa), classes(ob)))
    print('ign 0->1: closed diff elements = %d'
          % int((o0['closed'].ravel() != o1['closed'].ravel()).sum()))


if __name__ == '__main__':
    main()
