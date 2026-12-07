import sys, hashlib, os, glob

def stats(p):
    b = open(p, 'rb').read()
    crlf = b.count(b'\r\n')
    lf = b.count(b'\n')
    cr = b.count(b'\r')
    return dict(path=p, bytes=len(b), md5=hashlib.md5(b).hexdigest(),
                LF=lf, CRLF=crlf, bareCR=cr - crlf,
                lines_lf=lf + (0 if b.endswith(b'\n') else 1))

pk = sys.argv[1] if len(sys.argv) > 1 else 'ops/radius/v2571-yub'
for p in sorted(glob.glob(os.path.join(pk, 'op_*', '*'))):
    if os.path.isfile(p):
        print(stats(p))
