import io

P = r'build\v2157_verify.py'
s = io.open(P, encoding='utf-8', newline='').read()
n0 = len(s)

# ---- 静态检查：TAILPAD 不再有落盘点；o0/o1 两个面都走逐行写 ----
OLD = '''    n_tail = len(re.findall(r'RADIUS_TAILPAD\\(gO[01], a\\.o[01],', KSRC))
    print('   —— `RADIUS_TAILPAD` 落盘点 = %d 处（只剩 o0 的 kW 批量；o1 改逐行，必须 1）' % n_tail)
    if n_tail != 1:
        fails.append('TAILPAD write sites %d != 1' % n_tail)
'''
NEW = '''    n_tail = len(re.findall(r'RADIUS_TAILPAD\\(gO[01], a\\.o[01],', KSRC))
    n_g0 = len(re.findall(r'RadiusRowWriteG0\\(gO0, a\\.o0,', KSRC))
    print('   —— `RADIUS_TAILPAD` 落盘点 = %d 处（两个面都改逐行 ⇒ 必须 0）' % n_tail)
    print('   —— `o0` 逐行落盘点 `RadiusRowWriteG0(gO0, a.o0, ...)` = %d 处（阶段 6 唯一一处，必须 1）' % n_g0)
    if n_tail != 0:
        fails.append('TAILPAD write sites %d != 0' % n_tail)
    if n_g0 != 1:
        fails.append('o0 per-row write sites %d != 1' % n_g0)
    if 'GatherMask(u.spA.template ReinterpretCast<int32_t>(), u.row32,' in KSRC:
        fails.append('old o0 kW GatherMask compaction still present')
'''
assert s.count(OLD) == 1
s = s.replace(OLD, NEW)

# ---- 负对照：锚点从 TAILPAD 宏换到 `RadiusRow64Out` 自己的 RPAD ----
OLD = '''    old = 'RPAD((int64_t)(_dstOff) * 8, (int64_t)_hd * 8);'
    new = 'RPAD((int64_t)(_dstOff) * 8, (int64_t)_hd * 8 - 8);\''''
NEW = '''    old = 'RPAD(off * 8, (int64_t)hd * 8);'
    new = 'RPAD(off * 8, (int64_t)hd * 8 - 8);\''''
assert s.count(OLD) == 1, s.count(OLD)
s = s.replace(OLD, NEW)

io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('ok', n0, '->', len(s.encode('utf-8')))
