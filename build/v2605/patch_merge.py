import re, io
p = 'build/v2605/merge_c3vec.py'
s = io.open(p, encoding='utf-8', newline='').read()
s = s.replace("""        if n in APPLY:""", """        if n in KEEP_2596:
            out.extend(a[i1:i2])
            kept.append((n, tag, i1 + 1, i2, len(codedel), len(codeins)))
            continue
        if n in APPLY:""")
s = s.replace("""    skipped_code = []""", """    skipped_code = []
    kept = []""")
s = s.replace("""    if skipped_code:""", """    for r in kept:
        print('KEEP(v2596) n=%d %s a[%d:%d] codedel=%d codeins=%d' % r)
    if skipped_code:""")
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('patched')
