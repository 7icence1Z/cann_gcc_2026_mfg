"""Target admission arm: same v468-QBox, only replace coordinate compaction."""
import hashlib
import sys
from pathlib import Path

BLOBS = {
    "589106b13cb2df501d21a772bf1dce17596b219d",
    "ddbbe0f729f1d2c36fd3e827bf608d0bd477477e",
}
START = '                                    uint64_t ca = 0, cb = 0;\n'
END = """                                        packed = true;
                                    }
"""
NEW = """                                    // Reuse the original byte offsets to gather only
                                    // retained coordinates from the resident X AoS tile.
                                    auto off = pj.ReinterpretCast<uint32_t>();
                                    Gather(p0, raw, off, 0u, (uint32_t)count);
                                    PipeBarrier<PIPE_V>();
                                    Gather(p1, raw, off, 4u, (uint32_t)count);
                                    PipeBarrier<PIPE_ALL>();
                                    got = (uint32_t)count;
                                    qa = padded;
                                    packed = true;
"""


def swap(raw):
    if hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest() not in BLOBS:
        raise ValueError('not a pinned QBox arm from fc965d1c')
    s=raw.decode('utf-8')
    if s.count(START)!=1 or s.count(END)!=1:
        raise ValueError('missing/ambiguous QBox coordinate-pack block')
    a=s.index(START)
    b=s.index(END,a)+len(END)
    if s[a:b].count('GatherMask(')!=2:
        raise ValueError('not exactly two QBox coordinate packs')
    return (s[:a]+NEW+s[b:]).encode('utf-8')


if __name__=='__main__':
    Path(sys.argv[2]).write_bytes(swap(Path(sys.argv[1]).read_bytes()))
