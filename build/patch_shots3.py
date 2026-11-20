import io
P = "tools/shots.py"
s = io.open(P, encoding="utf-8").read()

# 1) 由 sid 前 4 字节还原提交墙钟（MongoDB ObjectId 口径）
helper = '''def sid_time(sid):
    """提交墙钟时间（+08:00）。MongoDB 风格 ObjectId 的前 4 字节是大端 Unix 秒，
    实测与手记时间一致（v164: sid 还原 11:39:13 / 手记 11:40:36）⇒ 判题 API 不返回时间也能恢复。"""
    try:
        ts = int(sid[:8], 16)
    except (ValueError, TypeError):
        return ""
    import datetime
    return datetime.datetime.fromtimestamp(
        ts, datetime.timezone(datetime.timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S")


def _fmt(r):'''
assert s.count("def _fmt(r):") == 1
s = s.replace("def _fmt(r):", helper)

# 2) 表里带上时间列，tsv 字段对齐
s = s.replace(
'''        c1, c2 = _fmt(r)
        rows.append((v, s, r.get("status", "?"), c1, c2))
    rows.sort(key=lambda t: t[0])''',
'''        c1, c2 = _fmt(r)
        rows.append((v, s, r.get("status", "?"), c1, c2))
    rows.sort(key=lambda t: (sid_time(t[1]) or "~", t[0]))''')

s = s.replace(
'''    print("%-24s %-26s %-14s %-22s %s" % ("variant", "sid", "overall", "case1", "case2"))
    print("-" * 118)
    for v, s, st, c1, c2 in rows:
        print("%-24s %-26s %-14s %-22s %s" % (v, s, st[:14], c1, c2))
        tsv.append("\\t\\t%s\\t%s\\t%s\\t%s\\t%s" % (v, s, c1, c2, st))''',
'''    hdr = "%-19s %-24s %-26s %-22s %s" % ("time(+08:00)", "variant", "sid", "case1", "case2")
    print(hdr)
    print("-" * len(hdr))
    for v, s, st, c1, c2 in rows:
        t = sid_time(s) or "?"
        print("%-19s %-24s %-26s %-22s %s" % (t[5:], v, s, c1, c2))
        tsv.append("%s\\t%s\\t%s\\t%s\\t%s\\t%s" % (t, v, s, c1, c2, st))''')

s = s.replace('''        for v, s2, st, c1, c2 in rows:
            body.append("| `%s` | `%s` | %s | %s |" % (v, s2, c1, c2))''',
'''        for v, s2, st, c1, c2 in rows:
            body.append("| %s | `%s` | `%s` | %s | %s |"
                        % (sid_time(s2) or "?", v, s2, c1, c2))''')

s = s.replace('''                "| variant | sid | 用例1 | 用例2 |", "|---|---|---|---|"]''',
'''                "| 提交时间(+08:00) | variant | sid | 用例1 | 用例2 |",
                "|---|---|---|---|---|"]''')
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("shots.py: 时间列已并入")
