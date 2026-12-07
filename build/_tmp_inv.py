import hashlib, io, os
p = 'ops/radius/v2262-us4-chunk'
rows = []
for r_, _, fs in os.walk(p):
    for f in fs:
        fp = os.path.join(r_, f)
        b = io.open(fp, 'rb').read()
        rows.append((os.path.relpath(fp, p).replace('\\','/'), len(b), hashlib.md5(b).hexdigest(), b.count(b'\r\n')))
rows.sort()
tot = 0
for n, ln, md5, cr in rows:
    if n.endswith(('.cpp', '.h')):
        tot += ln
    print('  %-32s %8d  %s  CRLF=%d' % (n, ln, md5, cr))
print('  四文件合计 = %d B (%.1f KB)，上限 390 KB，余量 %d B' % (tot, tot/1024.0, 390*1024-tot))
t = io.open(os.path.join(p,'op_kernel','radius.cpp'), encoding='utf-8', newline='').read()
for bad in ('PRINTF', 'getenv', 'printf', '[E]', '[实验', 'selvs[t]);   // [E]'):
    print('  含 %-10s : %s' % (bad, t.count(bad)))
print('  brace %d/%d   Gather(=%d  GatherMask(=%d' % (t.count('{'), t.count('}'), t.count('Gather('), t.count('GatherMask(')))
