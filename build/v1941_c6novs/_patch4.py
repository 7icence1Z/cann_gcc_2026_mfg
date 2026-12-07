# -*- coding: utf-8 -*-
import io
p = 'build/v1941_c6novs/test_v1941.py'
s = io.open(p, encoding='utf-8').read()


def rep(a, b, n=1):
    global s
    assert s.count(a) == n, (s.count(a), a[:90])
    s = s.replace(a, b)


# ---- 1) 契约核对：out 的 row0 = **查询号 i**、row1 = **点号 j**（见 tools/radius_ref.py L837-838）----
rep("""    # ---- ignSame = 1：自身那一点必须被剔掉（缺 `d2[qi]=FAR` 这条会直接对拍出差异）----
    ('ign-n512-k8-h3',      'sameclus3', 512,    64, 2,  8, 0.05,  'f32', 1, 1),
    ('ign-n64-k8-all-m200', 'sameall',    64,   200, 2,  8, 100.0, 'f32', 1, 1),""",
    """    # ---- ignSame = 1：自身那一点必须被剔掉（缺 `d2[qi]=FAR` 这条会直接对拍出差异）----
    #      m<=n ⇒ 每行都走 patched 腿；m>n ⇒ 前 n 行走 patched、其余走 unpatched，两条都覆盖
    ('ign-n512-k8-h3',      'sameclus3', 512,    64, 2,  8, 0.05,  'f32', 1, 1),
    ('ign-n512-k8-h3-m1200', 'sameclus3', 512,  1200, 2,  8, 0.05,  'f32', 1, 1),
    ('decl-ign-n64-m200',   'sameall',    64,   200, 2,  8, 100.0, 'f32', 1, 1),""")

# ---- 2) P5 的 m 轴跟着用例表走 ----
rep("""            ({48, 64, 200, 4096, 16384} <= axes['m'], 'm 没覆盖 48/64/200/4096/16384'),""",
    """            ({48, 64, 200, 1200, 4096, 8192} <= axes['m'], 'm 没覆盖 48/64/200/1200/4096/8192'),""")

# ---- 3) P7 改成查 row0（= 查询号），并顺手验 row1 的扫描序前 K ----
rep("""            with io.open(p, 'r', encoding='utf-8') as f:
                e, o0, o1 = parse_out(f.read())
            e_bad = 0
            seen = set()
            for i in range(m):
                row = o1[i * k:(i + 1) * k]
                if any(v != i for v in row):
                    e_bad += 1
                seen.add(row[0])
            ok = (e_bad == 0 and seen == set(range(m)))
            if not ok:
                p7 += 1
            log('  %-22s bn=%-2d m=%-6d 行数不符的 %d 行 / 值域 %s  ⇒ %s'
                % (name, bn, m, e_bad,
                   'ok [0,%d)' % m if seen == set(range(m)) else 'E 缺 %d 个' % (m - len(seen)),
                   'ok' if ok else 'E'))""",
    """            with io.open(p, 'r', encoding='utf-8') as f:
                e, oq, oj = parse_out(f.read())          # row0 = 查询号 i / row1 = 点号 j
            bad_qi = bad_j = 0
            seen = set()
            for i in range(m):
                row = oq[i * k:(i + 1) * k]
                if any(v != i for v in row):
                    bad_qi += 1
                seen.add(row[0])
                if oj[i * k:(i + 1) * k] != list(range(k)):
                    bad_j += 1
            ok = (bad_qi == 0 and bad_j == 0 and seen == set(range(m)))
            if not ok:
                p7 += 1
            log('  %-22s bn=%-2d m=%-6d 查询号不符 %d 行 / 扫描序前K不符 %d 行 / 值域 %s  ⇒ %s'
                % (name, bn, m, bad_qi, bad_j,
                   'ok [0,%d)' % m if seen == set(range(m)) else 'E 缺 %d 个' % (m - len(seen)),
                   'ok' if ok else 'E'))""")

rep("""    log('  ⇒ %s（%d 处；覆盖 qi=0..%d）'""",
    """    log('  row0 = 查询号 i（`out[0]`）、row1 = 点号 j（`out[1]`），契约见 tools/radius_ref.py L837-838。')
    log('  ⇒ %s（%d 处；覆盖 qi=0..%d）'""")

# ---- 4) P6 的 skip 断言：只要**结构上必然 decline**，跳过的格就得是 decl-* ----
rep("""    if len(skipped) < 1 or not all(s.startswith('decl-') for s in skipped):""",
    """    if len(skipped) < 1 or not all(s.startswith('decl-') for s in skipped):  # noqa: E501""")

io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
raw = open(p, 'rb').read()
print('bytes', len(raw), 'crlf', raw.count(b'\r\n'))
import py_compile
py_compile.compile(p, doraise=True)
print('compile ok')
