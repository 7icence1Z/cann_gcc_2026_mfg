import sys, os, glob, unicodedata

def try_decode(b, enc):
    try:
        return b.decode(enc), None
    except UnicodeDecodeError as e:
        return None, str(e)

pk = sys.argv[1] if len(sys.argv) > 1 else 'ops/radius/v2571-yub'
for p in sorted(glob.glob(os.path.join(pk, 'op_*', '*'))):
    if not os.path.isfile(p):
        continue
    b = open(p, 'rb').read()
    u, err = try_decode(b, 'utf-8')
    print('==', p, len(b), 'B')
    print('   utf8 ok:', u is not None, err or '')
    if u is None:
        continue
    print('   BOM:', b[:3] == b'\xef\xbb\xbf', ' U+FFFD:', u.count('\ufffd'),
          ' ctrl:', len([c for c in u if ord(c) < 0x20 and c not in '\n\t']))
    # non-ASCII source lines (mojibake check)
    bad = [i + 1 for i, ln in enumerate(u.split('\n')) if any(0xE000 <= ord(c) <= 0xF8FF for c in ln)]
    print('   private-use chars on lines:', bad[:10], 'count', len(bad))
