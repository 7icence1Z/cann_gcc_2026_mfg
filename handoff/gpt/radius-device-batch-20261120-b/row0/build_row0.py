"""Generate a read-only baseline -> isolated diagnostic candidate; no apply/submit."""
import argparse, difflib, hashlib, pathlib

BASE_MD5="7cb9b829557423c8f0d011d845853aca"
def one(s, before, after):
    assert s.count(before)==1, before[:60]
    return s.replace(before,after)

def produce(s):
    start=s.index("__aicore__ inline bool RadiusGridScan(")
    stop=s.index("\n#endif  // RADIUS_HAVE_VEC",start)
    c=s[start:stop]
    c=one(c, "    const int64_t kk  = a.k;", """    const int64_t kk  = a.k;
    constexpr uint32_t row0Slots = ((uint32_t)GrdChunk<DD>::NB / 2u) & ~7u;
    // Candidate only affects full physical row0 lines; row1 keeps its scalar writer.
    const uint64_t row0Phase = reinterpret_cast<uint64_t>(a.o0) & 63u;
    const int64_t row0Align = (int64_t)(((64u-row0Phase) & 63u) >> 3);
    const bool deferRow0 = kk >= 64 && (row0Phase & 7u) == 0u && a0 < b0 && row0Slots >= 8u;""")
    c=one(c, "    LocalTensor<uint32_t> qfl (TPosition::VECCALC, oQFL, (uint32_t)QM);",
       """    LocalTensor<uint32_t> qfl (TPosition::VECCALC, oQFL, (uint32_t)QM);
    // Reuse d2 AFTER this qbase finishes scanning. 8*row0Slots <= 4*NB bytes.
    LocalTensor<int64_t> row0Stage(TPosition::VECCALC, oD2, row0Slots);
    GlobalTensor<int64_t> row0GM;
    row0GM.SetGlobalBuffer(a.o0);""")
    # Confirm the exact qbase group anchor in the pinned source.
    c=one(c, "        const int64_t nq = ((qs1 - qbase) < QM) ? (qs1 - qbase) : QM;",
       """        const int64_t nq = ((qs1 - qbase) < QM) ? (qs1 - qbase) : QM;
        int64_t dmaLo = 0, dmaHi = 0;
        if (deferRow0) {
            const int64_t qLo = qbase * kk, qHi = (qbase + nq) * kk;
            const int64_t ownLo = qLo > a0 ? qLo : a0;
            const int64_t ownHi = qHi < b0 ? qHi : b0;
            if (ownLo < ownHi) {
                dmaLo = ownLo + ((row0Align - ownLo) & 7);
                dmaHi = ownHi - ((ownHi - row0Align) & 7);
                if (dmaHi <= dmaLo) { dmaLo = 0; dmaHi = 0; }
            }
        }""")
    c=one(c, "                        RadiusPut(a.o0, a.o1, (qbase + q) * kk + cntq, qbase + q, g, a0, b0, a1, b1);",
       """                        const int64_t s = (qbase + q) * kk + cntq;
                        if (s < dmaLo || s >= dmaHi) {
                            RadiusPut(a.o0, a.o1, s, qbase + q, g, a0, b0, a1, b1);
                        } else if (s >= a1 && s < b1) {
                            a.o1[s] = g;
                        }""")
    c=one(c, """                RadiusPut(a.o0, a.o1, i * kk + c, -1, -1, a0, b0, a1, b1);
            }
        }""", """                const int64_t s = i * kk + c;
                if (s < dmaLo || s >= dmaHi) {
                    RadiusPut(a.o0, a.o1, s, -1, -1, a0, b0, a1, b1);
                } else if (s >= a1 && s < b1) {
                    a.o1[s] = -1;
                }
            }
        }
        if (dmaHi > dmaLo) {
            PipeBarrier<PIPE_ALL>();  // vector lifetime of d2 has ended
            int64_t qi = dmaLo / kk;
            int64_t rank = dmaLo - qi * kk;
            int64_t hits = (int64_t)qct.GetValue((uint32_t)(qi - qbase));
            for (int64_t s = dmaLo; s < dmaHi; ) {
                const int64_t len = ((dmaHi - s) < row0Slots) ? (dmaHi - s) : row0Slots;
                int64_t j = 0;
                while (j < len) {
                    const bool found = rank < hits;
                    const int64_t run = (found ? hits : kk) - rank;
                    const int64_t u = ((len - j) < run) ? (len - j) : run;
                    const int64_t value = found ? qi : -1;
                    for (int64_t p = 0; p < u; ++p) {
                        row0Stage.SetValue((uint32_t)(j + p), value);
                    }
                    j += u;
                    rank += u;
                    if (rank == kk) {
                        rank = 0;
                        ++qi;
                        if (s + j < dmaHi) {
                            hits = (int64_t)qct.GetValue((uint32_t)(qi - qbase));
                        }
                    }
                }
                SetFlag<HardEvent::S_MTE3>(0);
                WaitFlag<HardEvent::S_MTE3>(0);
                DataCopyExtParams cp;
                cp.blockCount = (uint16_t)1u;
                cp.blockLen = (uint32_t)(8 * len);
                cp.srcStride = 0u;
                cp.dstStride = 0u;
                cp.rsv = 0u;
                DataCopyPad(row0GM[s], row0Stage, cp);
                SetFlag<HardEvent::MTE3_S>(0);
                WaitFlag<HardEvent::MTE3_S>(0);
                s += len;
            }
        }""")
    return s[:start]+c+s[stop:]

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("baseline",type=pathlib.Path)
    p.add_argument("outfile",type=pathlib.Path)
    p.add_argument("--diff", action="store_true")
    a=p.parse_args()
    raw=a.baseline.read_bytes()
    assert hashlib.md5(raw).hexdigest()==BASE_MD5
    before=raw.decode()
    after=produce(before)
    if a.diff:
        after="".join(difflib.unified_diff(before.splitlines(True),after.splitlines(True),
                       "a/op_kernel/radius.cpp","b/op_kernel/radius.cpp"))
    with a.outfile.open("x") as f:
        f.write(after)
