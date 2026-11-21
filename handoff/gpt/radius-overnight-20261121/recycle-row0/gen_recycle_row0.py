"""v501-thin: reuse dead scan scratch for burst row0, with original admission."""
from pathlib import Path
from hashlib import sha1
import sys

BASE = '147880f1feb4d3c161d941279cbca2f816b72702'

LAYOUT_OLD = """    const uint32_t oW0 = (ubEnd + 63u) & ~63u;
    const uint32_t oW1 = oW0 + (uint32_t)(WSLOT * 8);
    const uint32_t wEnd = oW1 + (uint32_t)(WSLOT * 8);
"""
LAYOUT_NEW = """    const uint32_t oldW0 = (ubEnd + 63u) & ~63u;
    const uint32_t rowBytes = (uint32_t)(WSLOT * 8);
    // [recycle] Reuse only after the scan, not while c0/c1/d2/tt are live.
    const bool reuse0 = NB == 2048 && (oC0 & 63u) == 0 &&
                        oIX >= oC0 && oIX - oC0 >= rowBytes;
    const uint32_t oW0 = reuse0 ? oC0 : oldW0;
    const uint32_t oW1 = oldW0 + (reuse0 ? 0u : rowBytes);
    const uint32_t wEnd = oW1 + rowBytes;
"""
PAD_OLD = """        // ---- 空槽收尾：(-1,-1)（第 125 炮定案，v332 同口径）----
        for (int64_t q = 0; q < nq; ++q) {
            const int64_t i = qbase + q;
            const int64_t cs = (int64_t)qct.GetValue((uint32_t)q);
"""
PAD_NEW = """        // Drain all old UB users before an S write can alias scan buffers.
        if (sk.defer0) { PipeBarrier<PIPE_ALL>(); }
        // ---- 空槽收尾：(-1,-1)（第 125 炮定案，v332 同口径）----
        for (int64_t q = 0; q < nq; ++q) {
            const int64_t i = qbase + q;
            const int64_t cs = (int64_t)qct.GetValue((uint32_t)q);
            if (sk.defer0) {
                for (int64_t c = 0; c < kk; ++c) {
                    sk.u0.SetValue((uint32_t)(q * kk + c), c < cs ? i : -1);
                }
            }
"""


def git_blob(b):
    return sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()


def generate(raw):
    if git_blob(raw) != BASE:
        raise ValueError('not the pinned v501-thin kernel')
    s=raw.decode('utf-8')
    changes=[
        ('    bool    burst;\n','    bool    burst;\n    bool    defer0;\n'),
        ('        u0.SetValue(t, vi);\n','        if (!defer0) { u0.SetValue(t, vi); }\n'),
        (LAYOUT_OLD,LAYOUT_NEW),
        ('    const bool wOK = (wEnd <= (188u * 1024u));',
         '    const bool wOK = (wEnd + (reuse0 ? rowBytes : 0u) <= (188u * 1024u));'),
        ('        sk.burst = bs;\n','        sk.burst = bs;\n        sk.defer0 = bs && reuse0;\n'),
        (PAD_OLD,PAD_NEW),
    ]
    for old,new in changes:
        if s.count(old) != 1:
            raise ValueError('missing or ambiguous edit: '+old[:60])
        s=s.replace(old,new)
    return s.encode('utf-8')


if __name__=='__main__':
    src,out=map(Path,sys.argv[1:])
    out.write_bytes(generate(src.read_bytes()))
