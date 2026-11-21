"""Positive-stride fix only, pinned v514 and v516."""
import hashlib,sys
from pathlib import Path
PINS={'e76c030231b1d0b051559285e7ab75aad9570300','29b0c8be291d878a70a52a13313bfff2a181faa6'}
def guard(raw):
    assert hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest() in PINS
    old=b'(a.k > 0) ? ((int64_t)4096 / a.k) : GRID_QMAX'
    new=b'(a.k > 0 && a.k <= 4096) ? ((int64_t)4096 / a.k) : GRID_QMAX'
    assert raw.count(old)==1
    return raw.replace(old,new)
if __name__=='__main__':
    a,b=map(Path,sys.argv[1:]);b.write_bytes(guard(a.read_bytes()))
