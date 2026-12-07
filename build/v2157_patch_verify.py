import io

P = r'build\v2157_verify.py'
s = io.open(P, encoding='utf-8', newline='').read()
n0 = len(s)

# ---------------- ① 静态检查：垫存区已删，改查逐行落盘 + o1 相位门 ----------------
OLD = '''    if 'const uint64_t stB = kW ? ((4ull * (uint64_t)rst * (uint64_t)nqMax + 31ull) & ~31ull) : 0ull;' not in KSRC:
        fails.append('stB is not 4*rst*nqMax')
    n_local = len(re.findall(r'gST\\[\\(uint32_t\\)\\(\\(qi - q0\\) \\* rst\\)\\]', KSRC))
    print('   —— 垫存区局部下标写点 `gST[(qi-q0)*rst]` = %d 处（4 条 S5 通路，必须 4）' % n_local)
    if n_local != 4:
        fails.append('staging local-index write sites %d != 4' % n_local)
    if 'DataCopyPad(u.row32, gST[(uint32_t)(tb * rst)],' not in KSRC:
        fails.append('S6 staging read is not local (tb*rst)')
'''
NEW = '''    if 'const uint64_t stB = 0ull;' not in KSRC:
        fails.append('stB is not 0 (staging must be deleted)')
    n_wr = len(re.findall(r'RadiusRow64Out\\(gO1, a\\.o1, ', KSRC))
    print('   —— `kW` 逐行落盘点 `RadiusRow64Out(gO1, a.o1, ...)` = %d 处（4 条 S5 通路，必须 4）' % n_wr)
    if n_wr != 4:
        fails.append('kW per-row write sites %d != 4' % n_wr)
    if 'gST[' in KSRC:
        fails.append('staging tensor gST is still referenced')
    if 'const bool o1A = (((uint64_t)a.o1 & 31ull) == 0ull);' not in KSRC:
        fails.append('o1 32B-phase gate (o1A) missing')
    if 'const int32_t qsMin = (kW && o1A) ? 0 : (int32_t)nqA;' not in KSRC:
        fails.append('qsMin is not o1A-aware')
    if 'const int32_t hN = (f16s || !o1A) ? 1 : 2;' not in KSRC:
        fails.append('hN is not o1A-aware')
    if 'const int32_t ph = (int32_t)((((uint64_t)gp + (uint64_t)off * 8ull) & 31ull) >> 3);' not in KSRC:
        fails.append('RadiusRow64Out phase computation missing')
    #   相位已知的负数控制：注释里必须写明「`kW` 行宽非 32 B 整倍数 ⇒ 逐行」，防止有人改回批量写
    if 'a.o1 & 63u' in KSRC:
        fails.append('old 64B o1 gate is still present')
'''
assert s.count(OLD) == 1, s.count(OLD)
s = s.replace(OLD, NEW)

# ---------------- ② TAILPAD 落盘点 2 -> 1（o1 的 S6 批量已删） ----------------
OLD = '''    n_tail = len(re.findall(r'RADIUS_TAILPAD\\(gO[01], a\\.o[01],', KSRC))
    print('   —— `RADIUS_TAILPAD` 落盘点 = %d 处（o1 的 S6 批量 + o0 的 kW 批量，必须 2）' % n_tail)
    if n_tail != 2:
        fails.append('TAILPAD write sites %d != 2' % n_tail)
'''
NEW = '''    n_tail = len(re.findall(r'RADIUS_TAILPAD\\(gO[01], a\\.o[01],', KSRC))
    print('   —— `RADIUS_TAILPAD` 落盘点 = %d 处（只剩 o0 的 kW 批量；o1 改逐行，必须 1）' % n_tail)
    if n_tail != 1:
        fails.append('TAILPAD write sites %d != 1' % n_tail)
'''
assert s.count(OLD) == 1
s = s.replace(OLD, NEW)

# ---------------- ③ syncAll 8 -> 7（kW 的 #6 随垫存区删除） ----------------
OLD = '''    print('   —— `RadiusGlobalCSR` 内 `syncAll()` = %d 次（6 外层 + 2 个 `kW`/`DD==2` 门内 = 8）'
          % len(calls))
    if len(calls) != 8:
        fails.append('syncAll count %d != 8' % len(calls))
'''
NEW = '''    print('   —— `RadiusGlobalCSR` 内 `syncAll()` = %d 次（6 外层 + `DD==2` 门内 1 次 = 7）'
          % len(calls))
    if len(calls) != 7:
        fails.append('syncAll count %d != 7' % len(calls))
'''
assert s.count(OLD) == 1
s = s.replace(OLD, NEW)

# ---------------- ④ 布局模型：stB=0 / o1A 门 ----------------
OLD = '''    stB = align32(4 * rst * nqMax) if kW else 0
'''
NEW = '''    stB = 0                      # [v2157 KEYFIX2] 垫存区整块删除
    o1A = ((m * k) % 4) == 0     # `o1 = o0 + m*k` 个 int64 ⇒ 32 B 相位对齐 ⟺ 4 | m*k
'''
assert s.count(OLD) == 1
s = s.replace(OLD, NEW)

OLD = '''    out = dict(kW=kW, kAln=kAln, rst=rst, qa=qa, gO=gO, stB=stB, f16s=f16s, nqMax=nqMax,
               nqA=nqA, npA=npA, dd=dd, k=k, n=n, m=m, planeXY=planeXY)'''
NEW = '''    out = dict(kW=kW, kAln=kAln, rst=rst, qa=qa, gO=gO, stB=stB, f16s=f16s, nqMax=nqMax,
               nqA=nqA, npA=npA, dd=dd, k=k, n=n, m=m, planeXY=planeXY, o1A=o1A)'''
assert s.count(OLD) == 1
s = s.replace(OLD, NEW)

OLD = '''        hN = 1 if f16s else 2
        for hi in range(hN):
            hO1c = True if f16s else (hi == 1)
            qsMin = 0 if kW else nqA'''
NEW = '''        hN = 1 if (f16s or not o1A) else 2      # o1 相位不齐时禁止 scratch 进 o1
        for hi in range(hN):
            hO1c = True if f16s else (hi == 1)
            qsMin = 0 if (kW and o1A) else nqA'''
assert s.count(OLD) == 1
s = s.replace(OLD, NEW)

io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('ok', n0, '->', len(s.encode('utf-8')))
