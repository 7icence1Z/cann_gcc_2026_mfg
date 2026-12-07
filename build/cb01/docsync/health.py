import io, os, sys

def health(p):
    raw = io.open(p, 'rb').read()
    t = raw.decode('utf-8')
    crlf = t.count('\r\n')
    bare = t.count('\r') - crlf
    ctrl = sorted(set(c for c in t if ord(c) < 0x20 and c not in '\n\t'))
    print('%-12s bytes=%d chars=%d lines=%d  crlf=%d bare_cr=%d ctrl=%r'
          % (p, len(raw), len(t), t.count('\n'), crlf, bare, ctrl))
    return len(raw)

for p in sys.argv[1:]:
    health(p)
