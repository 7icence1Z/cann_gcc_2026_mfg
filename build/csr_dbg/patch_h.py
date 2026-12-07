#!/usr/bin/env python3
"""H1: clamp C to 512 (length dependence).  H4: split the 1024-lane Gather into
512-lane gathers (semantics preserving; candidate real fix)."""
import sys, pathlib

mode = sys.argv[1]
p = pathlib.Path(sys.argv[2])
b = p.read_bytes()
assert b.count(b'\r\n') == 0, 'input already CRLF'

ANCHOR_C8 = b"    const int32_t c8 = (C + 7) & ~7;\n"
ANCHOR_G  = b"        Gather(B, A, iP.template ReinterpretCast<uint32_t>(), 0u, n8);\n"

if mode == 'H1':
    assert b.count(ANCHOR_C8) == 1, b.count(ANCHOR_C8)
    b = b.replace(ANCHOR_C8, b"    C = (C > 512) ? 512 : C;  // DBG H1: length dependence\n" + ANCHOR_C8)
elif mode == 'H4':
    assert b.count(ANCHOR_G) == 1, b.count(ANCHOR_G)
    new = (b"        for (uint32_t g = 0; g < n8; g += 512u) {  // DBG H4: 512-lane split\n"
           b"            const uint32_t gn = ((n8 - g) < 512u) ? (n8 - g) : 512u;\n"
           b"            Gather(B[g], A, iP[g].template ReinterpretCast<uint32_t>(), 0u, gn);\n"
           b"            PipeBarrier<PIPE_V>();\n"
           b"        }\n")
    b = b.replace(ANCHOR_G, new)
else:
    raise SystemExit('bad mode')

assert b.count(b'\r\n') == 0
p.write_bytes(b)
print('PATCH_OK %s crlf 0 bytes %d' % (mode, len(b)))
