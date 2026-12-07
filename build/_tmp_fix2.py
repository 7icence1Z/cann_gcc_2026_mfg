import io
p=r"build\v2158_dbg2.py"
s=io.open(p,encoding="utf-8").read()
s=s.replace('''    ('    const int64_t nq = qs1 - qs0;',''','''    ('    const int64_t nq = qs1 - qs0;\\n    // ===== [v2136 \\u00b7',''')
s=s.replace('''    assert core.count(old) == 1, old[:60]''','''    print('anchor', core.count(old), repr(old[:40]))
    assert core.count(old) == 1, old[:60]''')
io.open(p,"w",encoding="utf-8",newline="\n").write(s)
print("ok")
