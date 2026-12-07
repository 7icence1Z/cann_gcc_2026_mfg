import hashlib, io, os
P = os.path.join('ops','radius','v2571-yub')
files = ['op_kernel/radius.cpp','op_host/radius.cpp','op_kernel/radius_tiling.h','op_kernel/tiling_key_radius.h']
tot = 0
for f in files:
    p = os.path.join(P, f.replace('/', os.sep))
    b = open(p,'rb').read()
    tot += len(b)
    print('%-34s %8d B  md5 %s  CRLF %d  U+FFFD %d' % (f, len(b), hashlib.md5(b).hexdigest(), b.count(b'\r\n'), b.decode('utf-8','replace').count('\ufffd')))
print('total %d B  (upload cap 399360 B, 余量 %d B)' % (tot, 399360-tot))
