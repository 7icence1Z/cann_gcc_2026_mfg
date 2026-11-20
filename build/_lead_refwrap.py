# -*- coding: utf-8 -*-
"""[v218] 给 tools/radius_ref.py 加 wrap 窗口与两格矩阵项（可归因，不是迁就门禁）。

改动 4 处，每处都用 exactly-once 断言：
  1. golden()  窗口选择 -> 支持 window == 'wrap'（池 = 全数组，顺序从 xf 环绕）
  2. golden()  剔除/取值 -> 用 seq[jj] 取绝对号（wrap 下 jj 是 seq 内位置）
  3. bruteforce 同语义（--selftest 覆盖新格）
  4. _build_matrix 加 wrap-attrlocal-global-scan / wrap-attrlocal-local-scan
对既有 18 格 + 4 个专格必须逐位不变：旧路径 seq = arange(j0,j1)、abs_j = jj + j0。
"""
import hashlib
import io
import os

P = 'tools/radius_ref.py'
old_md5 = hashlib.md5(open(P, 'rb').read()).hexdigest()
t = open(P, encoding='utf-8', newline='').read()
crlf = t.count('\r\n')
assert crlf == 0, crlf


def once(old, new, tag):
    global t
    n = t.count(old)
    assert n == 1, '%s: count=%d' % (tag, n)
    t = t.replace(old, new)


# ---- 1. golden(): window 选择 ----
once(
    """        if xf > n:
            xf = n
        if window == 'full':
            j0, j1 = 0, n
        elif window == 'suffix':
            j0, j1 = xf, n
        else:  # 'closed'
            j0, j1 = xf, int(px[b_eff + 1])
        if j0 < 0:
            j0 = 0
        if j1 > n:
            j1 = n
        if j1 <= j0:
            continue
        xs = x[j0:j1]
""",
    """        if xf > n:
            xf = n
        seq = None
        if window == 'wrap':
            # [v218] H_wrap: cover the WHOLE point array (coverage identical to
            # 'full'), but open the scan at xf and wrap around:
            #   xf, xf+1, ..., n-1, 0, 1, ..., xf-1
            # Identical to 'full' whenever xf == 0, which is exactly the
            # single-batch case (ptr_x = [0, N]).
            s0 = xf if xf > 0 else 0
            if s0 > n:
                s0 = n
            seq = np.concatenate((np.arange(s0, n, dtype=np.int64),
                                  np.arange(0, s0, dtype=np.int64)))
            j0, j1 = 0, n
        else:
            if window == 'full':
                j0, j1 = 0, n
            elif window == 'suffix':
                j0, j1 = xf, n
            else:  # 'closed'
                j0, j1 = xf, int(px[b_eff + 1])
            if j0 < 0:
                j0 = 0
            if j1 > n:
                j1 = n
            if j1 <= j0:
                continue
        if seq is None:
            seq = np.arange(j0, j1, dtype=np.int64)
        xs = x[seq]
""", 'golden-window')

# ---- 2. golden(): 剔除与取值改成绝对号 ----
once(
    """        if excl == 'global':
            jj = jj[(jj + j0) != i]
        elif excl == 'local':
            jj = jj[(jj + j0 - xf) != (i - py[b])]
        if jj.size == 0:
            continue
        if jj.size > k:
            jj = jj[:k]
        if order == 'distidx':
            jj = np.sort(jj)        # emit the selected set in ascending j
        abs_j = jj + j0
        vals = abs_j if jframe == 'global' else abs_j - xf
        base = i * k
        out[0, base:base + jj.size] = i
        out[1, base:base + jj.size] = vals
""",
    """        abs_j = seq[jj]
        if excl == 'global':
            abs_j = abs_j[abs_j != i]
        elif excl == 'local':
            abs_j = abs_j[(abs_j - xf) != (i - py[b])]
        if abs_j.size == 0:
            continue
        if abs_j.size > k:
            abs_j = abs_j[:k]
        if order == 'distidx':
            abs_j = np.sort(abs_j)  # emit the selected set in ascending j
        vals = abs_j if jframe == 'global' else abs_j - xf
        base = i * k
        out[0, base:base + abs_j.size] = i
        out[1, base:base + abs_j.size] = vals
""", 'golden-tail')

# ---- 3. bruteforce: 同语义 ----
once(
    """        if c['window'] == 'full':
            j0, j1 = 0, n
        elif c['window'] == 'suffix':
            j0, j1 = xf, n
        else:
            j0, j1 = xf, int(px[b_eff + 1])
        j0 = max(j0, 0)
        j1 = min(j1, n)
        hits = []
        for j in range(j0, j1):
""",
    """        if c['window'] == 'wrap':
            s0 = max(0, min(xf, n))
            js = list(range(s0, n)) + list(range(0, s0))
        else:
            if c['window'] == 'full':
                j0, j1 = 0, n
            elif c['window'] == 'suffix':
                j0, j1 = xf, n
            else:
                j0, j1 = xf, int(px[b_eff + 1])
            js = list(range(max(j0, 0), min(j1, n)))
        hits = []
        for j in js:
""", 'bruteforce-window')

# ---- 4. 矩阵：加两格 ----
once(
    """    cells.append(dict(name='suffix-attrlocal-global-pystart', window='suffix',
""",
    """    # [v218] H_wrap -- pool = the whole array (same coverage as 'full'), scan
    # order opens at ptr_x[b_eff] and wraps around.  Not a member of the
    # window x excl x jframe grid (it is a *window x order* combination), so it
    # is a dedicated item like 'suffix-equalbatch-globalj'.
    for _jf in ('global', 'local'):
        cells.append(dict(name=f'wrap-attrlocal-{_jf}-scan', window='wrap',
                          excl='attrlocal', jframe=_jf, order='scan',
                          beyond='empty', batch='py', start='px', fill=FILL))
    cells.append(dict(name='suffix-attrlocal-global-pystart', window='suffix',
""", 'matrix')

with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t)
b = open(P, 'rb').read()
assert b.count(b'\r\n') == 0
s = b.decode('utf-8')
ctrl = [c for c in s if ord(c) < 0x20 and c not in '\n\t']
assert not ctrl, ctrl
print('radius_ref.py  old md5', old_md5)
print('               new md5', hashlib.md5(b).hexdigest())
print('               bytes', len(b), 'lines', b.count(b'\n'))
import py_compile
py_compile.compile(P, doraise=True)
print('py_compile OK')
