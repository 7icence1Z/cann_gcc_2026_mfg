import os, hashlib

SRC = r"ops\radius\v940-c2vec\op_kernel\radius.cpp"
DST = r"ops\radius\v1011-prefix512\op_kernel\radius.cpp"
H_SRC = r"ops\radius\v940-c2vec\op_host\radius.cpp"
H_DST = r"ops\radius\v1011-prefix512\op_host\radius.cpp"

b = open(SRC, "rb").read()
h = open(H_SRC, "rb").read()

# ---------- A1: NB dispatch (us shapes: n<=2048 && m<=128 -> 512) ----------
a1_old = b": (int64_t)GrdChunk<DD>::NB;"
a1_new = b": ((a.n <= 2048 && a.m <= 128) ? (int64_t)512 : (int64_t)GrdChunk<DD>::NB);"
assert b.count(a1_old) == 1, ("A1 anchor count", b.count(a1_old))
b = b.replace(a1_old, a1_new)

# ---------- A2: early quit (top of block loop) ----------
a2_old = (
    b"        for (int64_t nbase = lo; nbase < hi && remain > 0; nbase += NB) {\n"
    b"            const int64_t valid = ((hi - nbase) < NB) ? (hi - nbase) : NB;"
)
a2_new = (
    b"        for (int64_t nbase = lo; nbase < hi && remain > 0; nbase += NB) {\n"
    b"        // ===== [v1011-prefix512: single variable] prefix-limited scan =====\n"
    b"        //   At the top of each block: any query whose cntq already reached kk is marked done.\n"
    b"        //   When remain hits 0 the block loop exits immediately => fewer blocks fetched,\n"
    b"        //   less de-interleave, fewer GatherMask lanes. Semantics unchanged: the readout loop\n"
    b"        //   already guards `cntq < kk`, so scanning more points after cntq == kk can never\n"
    b"        //   write another slot (first-K order is preserved: points are still visited ascending).\n"
    b"        for (int64_t qq = 0; qq < nq; ++qq) {\n"
    b"            if ((qfl.GetValue((uint32_t)qq) == 0u) && (qct.GetValue((uint32_t)qq) >= (uint32_t)kk)) {\n"
    b"                qfl.SetValue((uint32_t)qq, 1u);\n"
    b"                if (remain > 0) { --remain; }\n"
    b"            }\n"
    b"        }\n"
    b"            const int64_t valid = ((hi - nbase) < NB) ? (hi - nbase) : NB;"
)
assert b.count(a2_old) == 1, ("A2 anchor count", b.count(a2_old))
b = b.replace(a2_old, a2_new)

os.makedirs(os.path.dirname(DST), exist_ok=True)
open(DST, "wb").write(b)
open(H_DST, "wb").write(h)

print("kernel delta bytes:", len(b) - os.path.getsize(SRC))
print("CRLF kernel:", b.count(b"\r\n"), "CRLF host:", h.count(b"\r\n"))
print("kernel md5:", hashlib.md5(b).hexdigest().upper())
print("host  md5:", hashlib.md5(h).hexdigest().upper())
