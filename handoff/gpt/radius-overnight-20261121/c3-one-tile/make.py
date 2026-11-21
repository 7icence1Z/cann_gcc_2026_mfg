from pathlib import Path
import hashlib,sys
s=Path(sys.argv[1]).read_bytes()
assert hashlib.sha256(s).hexdigest()=="1dd3e6935dc480473163de1a765fb66bc8cdd0de0bf401c6b37f30b5f8d36aaa"
s=s.decode()
a=s.index("    for (int64_t qbase = qs0; qbase < qs1; qbase += QM) {")
b=s.index("\n    return true;",a)
f=s[a:b]
def one(old,new):
    global f
    assert f.count(old)==1,old
    f=f.replace(old,new,1)
one("        int64_t remain = 0;","""        // No query state survives into another X tile on this arm.
        const bool oneTile = FP16 && DD == 2 && canScan && n > 0 && n <= NB;
        int64_t remain = oneTile ? nq : 0;""")
one("        for (int64_t q = 0; q < nq; ++q) {\n            if (FP16)","        if (!oneTile) for (int64_t q = 0; q < nq; ++q) {\n            if (FP16)")
one("                if (qfl.GetValue","                if (!oneTile && qfl.GetValue")
one("""                const float yy0 = qy0.GetValue((uint32_t)q);
                const float yy1 = qy1.GetValue((uint32_t)q);
                const float yy2 = (DD == 3) ? qy2.GetValue((uint32_t)q) : 0.0f;""","""                float yy0, yy1, yy2 = 0.0f;
                if (oneTile) {
                    __gm__ uint16_t *yh = reinterpret_cast<__gm__ uint16_t *>(a.y) + (qbase + q) * DD;
                    yy0 = RadiusHalf2Float(yh[0]);
                    yy1 = RadiusHalf2Float(yh[1]);
                } else {
                    yy0 = qy0.GetValue((uint32_t)q);
                    yy1 = qy1.GetValue((uint32_t)q);
                    yy2 = (DD == 3) ? qy2.GetValue((uint32_t)q) : 0.0f;
                }""")
one("                int64_t cntq = (int64_t)qct.GetValue((uint32_t)q);","                int64_t cntq = oneTile ? 0 : (int64_t)qct.GetValue((uint32_t)q);")
one("""                qct.SetValue((uint32_t)q, (uint32_t)cntq);
                if (cntq >= kk) { qfl.SetValue((uint32_t)q, 1u); --remain; }""","""                if (oneTile) {
                    for (; cntq < kk; ++cntq) {
                        RadiusPut(a.o0, a.o1, (qbase + q) * kk + cntq, -1, -1, a0, b0, a1, b1);
                    }
                } else {
                    qct.SetValue((uint32_t)q, (uint32_t)cntq);
                    if (cntq >= kk) { qfl.SetValue((uint32_t)q, 1u); --remain; }
                }""")
one("""        for (int64_t q = 0; q < nq; ++q) {
            const int64_t i = qbase + q;""","""        if (!oneTile) for (int64_t q = 0; q < nq; ++q) {
            const int64_t i = qbase + q;""")
Path(sys.argv[2]).write_text(s[:a]+f+s[b:])
