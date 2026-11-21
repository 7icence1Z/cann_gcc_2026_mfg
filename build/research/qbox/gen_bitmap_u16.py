#!/usr/bin/env python3
"""Generate the isolated uint16 bitmap gate from the pinned r4_03 source.

1. Extract build/devlab/research/c4/r4_03_packprobe.sh at commit
   1d10ff32e3e2586f877a3eb029c3633d707a6e03 to a temp file.
2. Run: python3 -B gen_bitmap_u16.py <base> <destination>; bash -n <destination>.
3. Run the generated script only in an authorized 910B3 devlab, not Judge.
   It inherits r4_03 device selection, so restrict the visible device as usual.
4. Success: BITMAP_BITEXACT cases=5 counts=513,496,15,2048,0.

Compared with the previous bitmap candidate only the AND tensor width and
paired lane count change. No change to byte layout, overlap, barriers, input,
or uint32 mask view at GatherMask. Public dav-2201 example lines 132-140:
https://gitcode.com/zhaohz_123/ops-math/blob/master/examples/fast_kernel_launch_example/csrc/gcm/dav-2201/gcm.asc
The public source does not verify inplace use or our SDK. If the combined
cases fail while full/empty controls pass, retest one disjoint destination
AND separately (don't interpret as a no-go on all bitmaps).

Cloud checks: pinned base hash, bash -n, idealized host mock 5 x 2049 slots.
No SDK build, NPU run, or speed claim. Keep all vector dependency barriers;
compare CANN's merged repair https://gitcode.com/cann/ops-math/pull/3902 .
"""
import hashlib
import pathlib
import sys

SHA = "eb3c090439c923aedc5e523bc61bb92c43c11842"
KERNEL = """    // Mode 23: isolated, build reusable axis masks once, then gather fixed suffix variants.
    if (mode == 23u) {
        constexpr uint32_t W = 2048u, STR = W + 1u, NCASE = 5u;
        if (m * kk < NCASE * STR || NB != W) { return; }
        // 2048 *elements* in each uint8 tensor, deliberately non-overlapping;
        // the packed mask has only W/32 uint32 words. This matches r4_03's
        // CompareScalar-capacity probe and does not depend on aliased views.
        LocalTensor<uint8_t> xlo(TPosition::VECCALC, oM8,             W);
        LocalTensor<uint8_t> xhi(TPosition::VECCALC, oM8 +     W,     W);
        LocalTensor<uint8_t> ylo(TPosition::VECCALC, oM8 + 2u * W,   W);
        LocalTensor<uint8_t> yhi(TPosition::VECCALC, oM8 + 3u * W,   W);
        LocalTensor<uint8_t> acc(TPosition::VECCALC, oBMP,           W);
        float pos = 0.0f, a = 0.0f, b = 0.0f;
        for (int32_t j = 0; j < (int32_t)W; ++j) {
            d2.SetValue(j, pos); c0.SetValue(j, a); c1.SetValue(j, b);
            pos += 1.0f;
            a += 5.0f; if (a >= 17.0f) { a -= 17.0f; }
            b += 7.0f; if (b >= 19.0f) { b -= 19.0f; }
        }
        PipeBarrier<PIPE_ALL>();
        CompareScalar(xlo, c0, 4.0f, CMPMODE::GE, W);
        CompareScalar(xhi, c0, 12.0f, CMPMODE::LE, W);
        CompareScalar(ylo, c1, 5.0f, CMPMODE::GE, W);
        CompareScalar(yhi, c1, 13.0f, CMPMODE::LE, W);
        PipeBarrier<PIPE_V>();
        for (uint32_t k = 0u; k < NCASE; ++k) {
            const float last = (k == 1u) ? 1978.0f : ((k == 2u) ? 63.0f : 2047.0f);
            // K=3 full mask, K=4 empty mask, 0..2 retain x/y and intersect a tail.
            CompareScalar(acc, d2, (k == 4u) ? -1.0f : last, CMPMODE::LE, W);
            PipeBarrier<PIPE_V>();
            if (k < 3u) {
                And(acc.ReinterpretCast<uint16_t>(), acc.ReinterpretCast<uint16_t>(),
                    xlo.ReinterpretCast<uint16_t>(), (int32_t)(W / 16u));
                PipeBarrier<PIPE_V>();
                And(acc.ReinterpretCast<uint16_t>(), acc.ReinterpretCast<uint16_t>(),
                    xhi.ReinterpretCast<uint16_t>(), (int32_t)(W / 16u));
                PipeBarrier<PIPE_V>();
                And(acc.ReinterpretCast<uint16_t>(), acc.ReinterpretCast<uint16_t>(),
                    ylo.ReinterpretCast<uint16_t>(), (int32_t)(W / 16u));
                PipeBarrier<PIPE_V>();
                And(acc.ReinterpretCast<uint16_t>(), acc.ReinterpretCast<uint16_t>(),
                    yhi.ReinterpretCast<uint16_t>(), (int32_t)(W / 16u));
                PipeBarrier<PIPE_V>();
            }
            uint64_t got = 0u;
            GatherMask(sl, ixs, acc.ReinterpretCast<uint32_t>(), true, W,
                       GatherMaskParams{1, 1, 0, 0}, got);
            PipeBarrier<PIPE_ALL>();
            const uint32_t at = k * STR;
            p0[at] = (int64_t)got;
            p1[at] = (int32_t)got;
            for (uint32_t i = 0; i < W; ++i) {
                const int32_t value = (i < got) ? sl.GetValue((int32_t)i) : -1;
                p0[at + 1u + i] = (int64_t)value;
                p1[at + 1u + i] = value;
            }
            PipeBarrier<PIPE_ALL>();
        }
        return;
    }

"""
CHECK = r'''            CK(aclrtMemcpy(got0.data(), (size_t)m * K * 8, do0, (size_t)m * K * 8, ACL_MEMCPY_DEVICE_TO_HOST));
            CK(aclrtMemcpy(got1.data(), (size_t)m * K * 4, do1, (size_t)m * K * 4, ACL_MEMCPY_DEVICE_TO_HOST));
            rd((std::string(dir) + "/bitmap_ref.bin").c_str(), ref0, (size_t)5 * 2049);
            for (size_t i = 0; i < ref0.size(); ++i) {
                if (got0[i] != ref0[i] || got1[i] != ref0[i]) {
                    printf("BITMAP_FAIL case=%zu slot=%zu got=%lld/%d expected=%lld\n",
                           i / 2049, i % 2049, (long long)got0[i], got1[i], (long long)ref0[i]);
                    return 6;
                }
            }
            printf("BITMAP_BITEXACT cases=5 counts=%lld,%lld,%lld,%lld,%lld\n",
                   (long long)got0[0], (long long)got0[2049], (long long)got0[4098],
                   (long long)got0[6147], (long long)got0[8196]);
'''
DATA = """import sys, pathlib, struct
H = pathlib.Path(sys.argv[1])
H.joinpath("x.bin").write_bytes(bytes(2048 * 2 * 4))
H.joinpath("q.bin").write_bytes(bytes(190 * 2 * 4))
H.joinpath("meta.txt").write_text("190 64 2048 1\\n")
x = {j for j in range(2048) if 4 <= (j * 5) % 17 <= 12}
y = {j for j in range(2048) if 5 <= (j * 7) % 19 <= 13}
rows = [sorted(x & y & set(range(n))) for n in (2048, 1979, 64)]
rows += [list(range(2048)), []]
H.joinpath("bitmap_ref.bin").write_bytes(b"".join(
    struct.pack("<2049q", len(row), *row, *([-1] * (2048 - len(row)))) for row in rows
))
print("BITMAP_EXPECT_COUNTS", [len(row) for row in rows])
"""

def one(s, old, new):
    if s.count(old) != 1:
        raise ValueError(f"nonunique anchor: {old[:70]!r}")
    return s.replace(old, new, 1)

def generate(s):
    s = one(s, "B=/workspace/dsh/builds/c4cost\n", 'B=$(mktemp -d "${TMPDIR:-/tmp}/radius-bitmap.XXXXXXXX") || exit $?\n')
    s = one(s, "H=/workspace/dsh/harness/c4cost\nrm -rf $B $H\n", "H=$B/harness\nprintf 'BITMAP_WORKDIR=%s\\n' \"$B\"\n")
    s = one(s, "    const uint32_t ubEnd = cur;", "    const uint32_t oBMP = cur; cur += 2048u;\n    const uint32_t ubEnd = cur;")
    s = one(s, "    float sinkf = 0.0f;", KERNEL + "    float sinkf = 0.0f;")
    p = s.index("python3 - \"$H\" <<'PY'\n")
    q = s.index("\nPY\n", p)
    s = s[:p] + "python3 - \"$H\" <<'PY'\n" + DATA.rstrip() + s[q:]
    s = one(s, "const int MODES[3] = {0, 20, 22};", "const int MODES[1] = {23};")
    s = one(s, "mi < 3", "mi < 1")
    s = one(s, "            int rc2 = (int)aclnnRadiusCost", """            std::fill(got0.begin(), got0.end(), (int64_t)-2);
            std::fill(got1.begin(), got1.end(), (int32_t)-2);
            CK(aclrtMemcpy(do0, (size_t)m * K * 8, got0.data(), (size_t)m * K * 8, ACL_MEMCPY_HOST_TO_DEVICE));
            CK(aclrtMemcpy(do1, (size_t)m * K * 4, got1.data(), (size_t)m * K * 4, ACL_MEMCPY_HOST_TO_DEVICE));
            int rc2 = (int)aclnnRadiusCost""")
    p = s.index('            const char* ver = "-";')
    q = s.index("            aclDestroyTensor(tp);", p)
    s = s[:p] + CHECK + s[q:]
    # Don't lose the child's status to an output-tail pipeline.
    p = s.index('    $H/driver $H 21 2>&1 | tail -60')
    return s[:p] + '    "$H/driver" "$H"\nexit $?\n'

if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage: gen_bitmap_u16.py path/to/pinned/r4_03_packprobe.sh probe.sh")
    raw = pathlib.Path(sys.argv[1]).read_bytes()
    if hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() != SHA:
        raise SystemExit("base Git blob mismatch")
    pathlib.Path(sys.argv[2]).write_bytes(generate(raw.decode()).encode())
