#!/usr/bin/env python3
"""Generate two-arm bitmap primitive probe; no CANN or device action here."""
import hashlib
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "bitmap_candidate"))
from gen_probe import SHA, KERNEL as BASE_KERNEL, DATA as BASE_DATA, generate as base_generate, one

POS = "        for (uint32_t k = 0u; k < NCASE; ++k) {"
WORD_CHECK = """        // Dump the raw x/y words as signed int32 widened to int64.
        // Inspecting both directions detects errors that could cancel after an AND.
        PipeBarrier<PIPE_ALL>();
        for (uint32_t i = 0u; i < W / 32u; ++i) {
            const int32_t a_word = xm.ReinterpretCast<int32_t>().GetValue((int32_t)i);
            const int32_t b_word = ym.ReinterpretCast<int32_t>().GetValue((int32_t)i);
            p0[NCASE * STR + i] = (int64_t)a_word;
            p1[NCASE * STR + i] = a_word;
            p0[NCASE * STR + W / 32u + i] = (int64_t)b_word;
            p1[NCASE * STR + W / 32u + i] = b_word;
        }
"""
BODY = """        // mode23: explicit GE and LE. mode24: nested LE prefixes.
        if (mode == 23u) {
            CompareScalar(xlo, c0, 4.0f, CMPMODE::GE, W);
            CompareScalar(ylo, c1, 5.0f, CMPMODE::GE, W);
        } else {
            // Integer-valued synthetic coordinates only: !LE(3) equals GE(4).
            CompareScalar(xlo, c0, 3.0f, CMPMODE::LE, W);
            CompareScalar(ylo, c1, 4.0f, CMPMODE::LE, W);
        }
        CompareScalar(xhi, c0, 12.0f, CMPMODE::LE, W);
        CompareScalar(yhi, c1, 13.0f, CMPMODE::LE, W);
        PipeBarrier<PIPE_V>();
        if (mode == 23u) {
            And(xm.ReinterpretCast<uint32_t>(), xhi.ReinterpretCast<uint32_t>(),
                xlo.ReinterpretCast<uint32_t>(), (int32_t)(W / 32u));
            And(ym.ReinterpretCast<uint32_t>(), yhi.ReinterpretCast<uint32_t>(),
                ylo.ReinterpretCast<uint32_t>(), (int32_t)(W / 32u));
        } else {
            // [UNVERIFIED on contest CANN] For nested L subset H, H-L = H&~L.
            Sub(xm.ReinterpretCast<int32_t>(), xhi.ReinterpretCast<int32_t>(),
                xlo.ReinterpretCast<int32_t>(), (int32_t)(W / 32u));
            Sub(ym.ReinterpretCast<int32_t>(), yhi.ReinterpretCast<int32_t>(),
                ylo.ReinterpretCast<int32_t>(), (int32_t)(W / 32u));
        }
        PipeBarrier<PIPE_V>();
"""
SHARED = """            if (k < 3u) {
                And(acc.ReinterpretCast<uint32_t>(), acc.ReinterpretCast<uint32_t>(),
                    xm.ReinterpretCast<uint32_t>(), (int32_t)(W / 32u));
                PipeBarrier<PIPE_V>();
                And(acc.ReinterpretCast<uint32_t>(), acc.ReinterpretCast<uint32_t>(),
                    ym.ReinterpretCast<uint32_t>(), (int32_t)(W / 32u));
                PipeBarrier<PIPE_V>();
            }
"""

def new_kernel():
    s = BASE_KERNEL.replace("Mode 23: isolated, build reusable axis masks once, then gather fixed suffix variants.", "Modes 23/24: GE+LE+And vs nested LE+Sub, then common tail and GatherMask.")
    s = one(s, "if (mode == 23u)", "if (mode == 23u || mode == 24u)")
    s = one(s, "m * kk < NCASE * STR", "m * kk < NCASE * STR + 2u * (W / 32u)")
    s = one(s, "        float pos = ", """        LocalTensor<uint8_t> xm(TPosition::VECCALC, oBMP + W,     W);
        LocalTensor<uint8_t> ym(TPosition::VECCALC, oBMP + 2u * W, W);
        float pos = """)
    left = s.index("        CompareScalar(xlo")
    right = s.index(POS)
    s = s[:left] + BODY + WORD_CHECK + s[right:]
    left = s.index("            if (k < 3u)")
    right = s.index("            uint64_t got")
    return s[:left] + SHARED + s[right:]

KERNEL = new_kernel()
DATA = BASE_DATA + r'''
def signed(w):
    return w if w < 2**31 else w - 2**32
def axes_words(a, scale, mod, lo, hi):
    groups = {}
    ws = []
    for start in range(0, 2048, 32):
        lanes = [(j*scale) % mod for j in range(start,start+32)]
        low = sum(1<<i for i,v in enumerate(lanes) if v < lo)
        high = sum(1<<i for i,v in enumerate(lanes) if v <= hi)
        expected = sum(1<<i for i in range(32) if start+i in a)
        assert (low & ~high) == 0
        group = (high >> 31, low >> 31)
        groups[group] = groups.get(group, 0)+1
        assert signed(high) - signed(low) == signed(expected)
        ws.append(signed(expected))
    assert set(groups) == {(0,0),(1,0),(1,1)}
    assert min(ws) < 0
    print("BITMAP_SIGN_WORDS", mod, sorted(groups.items()))
    return ws
ref = H.joinpath("bitmap_ref.bin")
with ref.open("ab") as f:
    f.write(struct.pack("<128q", *(axes_words(x,5,17,4,12)+axes_words(y,7,19,5,13))))
'''

OLD_DEV = """        int ok = -1;
        const int cand[8] = {0, 1, 2, 3, 4, 5, 6, 7};
        for (int i = 0; i < 8 && ok < 0; ++i) { if (aclrtSetDevice(cand[i]) == 0) { ok = cand[i]; } }
        if (ok < 0) { printf("no usable device\\n"); return 3; }
        printf("DEVICE=%d\\n", ok);"""
NEW_DEV = r'''        const char* s = std::getenv("RADIUS_BITMAP_DEVICE");
        if (!s || *s < '0' || *s > '9') { printf("Specify RADIUS_BITMAP_DEVICE explicitly\n"); return 3; }
        char* end = nullptr;
        const long dev = std::strtol(s, &end, 10);
        if (*end || dev < 0 || dev > 2147483647L) { printf("Invalid device id\n"); return 3; }
        CK(aclrtSetDevice((int)dev));
        printf("DEVICE=%ld\n", dev);'''

def generate(s):
    s = one(base_generate(s), BASE_KERNEL, KERNEL)
    s = one(s, "oBMP = cur; cur += 2048u;", "oBMP = cur; cur += 6144u;")
    s = one(s, BASE_DATA.rstrip(), DATA.rstrip())
    s = one(s, "MODES[1] = {23};", "MODES[2] = {23, 24};")
    s = one(s, "mi < 1", "mi < 2")
    s = one(s, "(size_t)5 * 2049);", "(size_t)5 * 2049 + 128);")
    s = one(s, 'printf("BITMAP_FAIL case=%zu slot=%zu got=%lld/%d expected=%lld\\n",\n                           i / 2049, i % 2049,',
               'printf("BITMAP_FAIL mode=%d row=%zu slot=%zu got=%lld/%d expected=%lld\\n",\n                           mode, i / 2049, i % 2049,')
    s = one(s, 'printf("BITMAP_BITEXACT cases=5 counts=%lld,%lld,%lld,%lld,%lld\\n",\n',
               'printf("BITMAP_BITEXACT mode=%d cases=5 raw_words=128 counts=%lld,%lld,%lld,%lld,%lld\\n",\n                   mode,\n')
    s = one(s, OLD_DEV, NEW_DEV)
    s = one(s, "ASCEND_CUSTOM_OPP_PATH=$I:$ASCEND_CUSTOM_OPP_PATH", "ASCEND_CUSTOM_OPP_PATH=$I")
    # Require a device explicitly before doing any build/install.
    s = one(s, "set +e\n", '''case ${RADIUS_BITMAP_DEVICE:-} in
    ""|*[!0-9]*) echo "Specify your assigned RADIUS_BITMAP_DEVICE ordinal" >&2; exit 2 ;;
esac
set +e
''')
    return s

if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage: gen_sub_probe.py path/to/pinned/r4_03_packprobe.sh probe.sh")
    raw = pathlib.Path(sys.argv[1]).read_bytes()
    if hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() != SHA:
        raise SystemExit("base Git blob mismatch")
    pathlib.Path(sys.argv[2]).write_bytes(generate(raw.decode()).encode())
