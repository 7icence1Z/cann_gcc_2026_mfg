import io, os

PKG = r'D:\cann_gcc_2026_mfg\ops\radius\v2291-c5-flatq3'
tot = 0
rows = []
for dp, dn, fn in os.walk(PKG):
    for f in sorted(fn):
        p = os.path.join(dp, f)
        b = open(p, 'rb').read()
        rel = os.path.relpath(p, PKG)
        crlf = b.count(b'\r\n')
        bom = b.startswith(b'\xef\xbb\xbf')
        rows.append((rel, len(b), crlf, bom))
        tot += len(b)
for rel, ln, crlf, bom in rows:
    print('%-34s %8d crlf=%d bom=%s' % (rel, ln, crlf, bom))
four = sum(ln for rel, ln, _, _ in rows if not rel.endswith('.md'))
print('TOTAL(all, incl. NOTES.md) = %d' % tot)
print('4 uploaded files = %d' % four)
# 交付约束只针对**上传的 4 个文件**（NOTES.md 不上传）⇒ 上限按 4 文件算，TOTAL 仅供参考。
print('cap 386000 (4 files) -> headroom %d' % (386000 - four))
