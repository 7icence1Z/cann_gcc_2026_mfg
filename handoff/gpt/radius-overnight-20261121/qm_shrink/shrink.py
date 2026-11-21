"""Generate capacity-only v501 variant. No host, writer or ordering edits."""
import hashlib
from pathlib import Path
import sys
PIN='147880f1feb4d3c161d941279cbca2f816b72702'
OLD='    const int64_t QM  = GRID_QMAX;'
NEW='''    const int64_t qOwned = qs1 - qs0;
    const int64_t QM = qOwned <= 0 ? 1 : (qOwned < GRID_QMAX ? qOwned : GRID_QMAX);'''
def build(raw):
    assert hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()==PIN
    s=raw.decode('utf-8')
    assert s.count(OLD)==1
    return s.replace(OLD,NEW).encode('utf-8')
if __name__=='__main__':
    a,b=map(Path,sys.argv[1:]); b.write_bytes(build(a.read_bytes()))
