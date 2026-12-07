import io, os, shutil, hashlib, sys
P = r'D:\cann_gcc_2026_mfg\ops\radius\v2277-flat-idx\op_kernel\radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()
print('before', len(s.encode('utf-8')), 'CRLF', s.count('\r\n'))
shutil.copyfile(P, P + '.bakv3')

def rep(a, b, n=1):
    global s
    if s.count(a) != n:
        print('MISS(%d!=%d): %r' % (s.count(a), n, a[:90])); sys.exit(1)
    s = s.replace(a, b)

OLD = '''        const float bx0 = X0 + sw * (float)(scx - 1), bx1 = X0 + sw * (float)(scx + 2);
        const float by0 = Y0 + sh * (float)(scy - 1), by1 = Y0 + sh * (float)(scy + 2);
        const float cx0 = (scx == 0) ? -3.0e38f : (X0 + sw * (float)scx);
        const float cx1 = (scx == 7) ? 3.0e38f : (cx0 + sw);
        const float cy0 = (scy == 0) ? -3.0e38f : (Y0 + sh * (float)scy);
        const float cy1 = (scy == 4) ? 3.0e38f : (cy0 + sh);
'''
NEW = '''        // 中心格：边界必须从 X0/Y0 的有限基算起——cx0 写成 -3e38 后再 +sw 仍是 -3e38，
        // 首格会退化成空盒，使每核 1/5 行 + 1/8 列的查询永不被任何子格选中（约 30% 丢行）。
        const float cx0 = (scx == 0) ? -3.0e38f : (X0 + sw * (float)scx);
        const float cx1 = (scx == 7) ? 3.0e38f : (X0 + sw * (float)(scx + 1));
        const float cy0 = (scy == 0) ? -3.0e38f : (Y0 + sh * (float)scy);
        const float cy1 = (scy == 4) ? 3.0e38f : (Y0 + sh * (float)(scy + 1));
        // 池格：格盒 ±r 再夹到本核点池 [px0,px1]（3x3 格在 sw<r 时不够，这里与 r 无关地正确）
        const float u0 = cx0 - a.r, u1 = cx1 + a.r, v0 = cy0 - a.r, v1 = cy1 + a.r;
        const float bx0 = (u0 > px0) ? u0 : px0, bx1 = (u1 < px1) ? u1 : px1;
        const float by0 = (v0 > py0) ? v0 : py0, by1 = (v1 < py1) ? v1 : py1;
'''
rep(OLD, NEW)

open(P, 'w', encoding='utf-8', newline='').write(s)
b = io.open(P, 'rb').read()
print('after', len(b), 'CRLF', b.count(b'\r\n'), 'BOM', b[:3] == b'\xef\xbb\xbf',
      'md5', hashlib.md5(b).hexdigest())
