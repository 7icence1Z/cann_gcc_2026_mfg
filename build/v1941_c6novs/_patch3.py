# -*- coding: utf-8 -*-
import io
p = 'build/v1941_c6novs/test_v1941.py'
s = io.open(p, encoding='utf-8').read()


def rep(a, b, n=1):
    global s
    assert s.count(a) == n, (s.count(a), a[:80])
    s = s.replace(a, b)


# ---- 1) zero 形态：原实现 `y = 0..m-1 + 1000` 会与 `x = 0..n-1` 撞上（h=1 而非 0）----
rep("""    elif pat == 'zero':
        x = pat_line(n, d)
        y = pat_line(m, d)
        y[:, 0] += np.float32(1000.0)""",
    """    elif pat == 'zero':
        x = pat_line(n, d)
        y = pat_line(m, d)
        y[:, 0] += np.float32(1.0e6)          # 远在天边：h 恒 0（+1000 会和 x 自己撞上）""")

# ---- 2) f16 反例必须用 fp16 可精确表示的形态（clus 的 0.01 偏移写不出 f16）----
rep("""    ('decl-f16-n4097',      'clus5',    4097,    16, 2,  8, 0.05,  'f16', 0, 1),""",
    """    ('decl-f16-n4097',      'allhit',   4097,    16, 2,  8, 100.0, 'f16', 0, 1),""")

# ---- 3) P7 的格必须让臂真跑：n=64 < 256 ⇒ 挂载点都进不去（P2 已如实报 0/0）----
rep("""    ('qi-n64-k8-m4096',     'allhit',     64,  4096, 2,  8, 100.0, 'f32', 0, 1),
    ('qi-n64-k8-m16384',    'allhit',     64, 16384, 2,  8, 100.0, 'f32', 0, 1),""",
    """    ('qi-n256-k8-m4096',    'allhit',    256,  4096, 2,  8, 100.0, 'f32', 0, 1),
    ('qi-n256-k8-m8192',    'allhit',    256,  8192, 2,  8, 100.0, 'f32', 0, 1),""")

# ---- 4) 几何检查只对「臂真跑」的格有意义（decline 格的 k/n 本来就越界）----
rep("""    for (name, pat, n, m, d, k, r, dt, ign, by) in cases:
        nvu = n""",
    """    for (name, pat, n, m, d, k, r, dt, ign, by) in cases:
        if arm_expect(m, bns[0], n, k, r, d, dt, by) == (0, 0) or \\
                arm_expect(m, bns[0], n, k, r, d, dt, by)[0] == 0:
            log('  %-22s %6d %4d   decline ⇒ 跳过几何检查（该格由 P2 的 `hit==0 ∧ decl>0` 管）'
                % (name, n, k))
            continue
        nvu = n""")

rep("""    # 每核 rowOff 对齐（对最大的 bn 逐核逐查询验）
    for (name, pat, n, m, d, k, r, dt, ign, by) in cases:
        for bn in bns:""",
    """    # 每核 rowOff 对齐（对每个 bn 逐核逐查询验；decline 格跳过）
    for (name, pat, n, m, d, k, r, dt, ign, by) in cases:
        if arm_expect(m, bns[0], n, k, r, d, dt, by)[0] == 0:
            continue
        for bn in bns:""")

# ---- 5) P7 的 m 值域打印跟着改 ----
rep("""    log('  ⇒ %s（%d 处；覆盖 qi=0..%d）'
        % ('PASS' if p7 == 0 else 'FAIL', p7,
           max([t[3] for t in CASES if t[0].startswith('qi-')] or [0])))""",
    """    log('  ⇒ %s（%d 处；覆盖 qi=0..%d）'
        % ('PASS' if p7 == 0 else 'FAIL', p7,
           max([t[3] for t in CASES if t[0].startswith('qi-')] or [0]) - 1))""")

io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
raw = open(p, 'rb').read()
print('bytes', len(raw), 'crlf', raw.count(b'\r\n'))
import py_compile
py_compile.compile(p, doraise=True)
print('compile ok')
