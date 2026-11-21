"""DevLab-only v468 diagnostic: narrow the per-query GatherMask completion fence."""
import argparse
import hashlib
from pathlib import Path

BASE = "6216dbfb94d91964057a60887b8b6f6e1fbfaa69"
OLD = """                PipeBarrier<PIPE_ALL>();   // V(GatherMask) 写完 → 标量读 sel（与 v355 同位同形态）
"""
NEW = """                SetFlag<HardEvent::V_S>(0);  // Narrow only GatherMask completion; keep the original next S_V.
                WaitFlag<HardEvent::V_S>(0); // Vector sel write -> scalar consumer.
"""


def githash(b):
    return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()


def generate(raw):
    if githash(raw) != BASE:
        raise ValueError('Expected pinned v468 kernel blob')
    s = raw.decode('utf-8')
    if s.count(OLD)!=1:
        raise ValueError('Expected exactly one GatherMask completion fence')
    a=s.index(OLD)
    assert 'GatherMask(sel,' in s[a-260:a]
    assert 'SetFlag<HardEvent::S_V>(0);' in s[a-3800:a]
    return s.replace(OLD,NEW).encode('utf-8')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('src',type=Path)
    p.add_argument('out',type=Path)
    args=p.parse_args()
    args.out.write_bytes(generate(args.src.read_bytes()))
