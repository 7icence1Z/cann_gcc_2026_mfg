# One-prefix int32 Sub, isolated 910B3 correctness probe

This A/B runs both modes from the same custom-op binary and fixed integer
coordinates. A (23) forms each band as GE(lo) AND LE(hi). B (24) forms
each band by subtracting LE(lo−1) from LE(hi) with signed int32 lanes.
The reinterpreted masks are packed original-j positions. For nested words
L subset H, no bit of L is absent in H, so H−L is H AND NOT L with no borrow.
Under signed reinterpretation, both negative or both nonnegative values
subtract nonnegatively within range; the differing-sign case H negative,
L nonnegative gives a representable negative because bitwise inclusion
implies the unsigned magnitude ordering. The reverse sign case is invalid.
The `lo−1` mapping is valid only for this integer fixture. Real cut selection
must prove that the lower cut already fails the rounded radius predicate.

Both arms share tail masks and original-j GatherMask; check every slot in
both output dtypes, and both raw axis-mask words independently before
intersection. The x/y words jointly exercise permitted (Hsign,Lsign) =
00,10,11. Axis x counts 15/33/16; axis y 16/30/18. Checks include 2048 valid,
partial word 1979, small 64, full and empty. Padding is explicit: GatherMask
always runs a 2048-lane aligned span, the tail mask must reject invalid j
even when their synthetic coordinates pass the band.

## Run locally, not as a contest submission

Keep this directory next to `bitmap_candidate/` (generator and host-mock
dependencies). Use a checkout containing the pinned original harness, CANN
9.2.1 aarch64, the original harness dependencies/msopgen, and an assigned 910B3.

```bash
BASE=$(mktemp /tmp/r4_03-sub-base.XXXXXXXX)
OUT=$(mktemp /tmp/r4_03-sub-probe.XXXXXXXX)
git show 1d10ff32e3e2586f877a3eb029c3633d707a6e03:build/devlab/research/c4/r4_03_packprobe.sh >"$BASE"
python3 -B /path/to/bitmap_sub_probe/gen_sub_probe.py "$BASE" "$OUT"
bash -n "$OUT"
# Substitute only your already-assigned ACL ordinal; the script never auto-selects a device.
TMPDIR=/tmp RADIUS_BITMAP_DEVICE="$ASSIGNED_DEVICE" bash "$OUT"
```

Set `ASSIGNED_DEVICE` to the assigned ordinal (for example `RADIUS_BITMAP_DEVICE=3`
only if that ordinal was assigned). The script requires an explicit ordinal
before setup. The build/install are private to a fresh `BITMAP_WORKDIR`;
the driver uses only that custom OPP path. No repo or global CANN writes are
intended. Do not run in a shared unallocated device session. The patch
is included for review, and applied to the exact base it matches the generated
script byte-for-byte.

## Decision

Pass requires both lines and exit zero:
```
BITMAP_BITEXACT mode=23 cases=5 raw_words=128 counts=513,496,15,2048,0
BITMAP_BITEXACT mode=24 cases=5 raw_words=128 counts=513,496,15,2048,0
```

- If Sub compiles but is wrong, expect A to pass and B to fail. Raw words
  live at flattened slots 10245–10372 (mode failure reports row 5, slots
  0–127): first 64 x, second 64 y. Rows 0–4 are compacted outputs.
- If A fails, stop: comparison packing, raw layout, mask intersection,
  gather or contract is not established here. If B build rejects the
  overload, it can block compilation of both arms; use the earlier
  `bitmap_candidate` A-only probe to isolate baseline from new API support.
- Even if both pass, the result proves no performance claim and does not
  certify production UB, FP32 cut math, or B's cost versus A.

Checks done off-device: exact base-blob digest; generator + `bash -n`;
missing-ordinal fail-closed; byte-identical diff application; `python3 -B
selftest.py` compiled the generated kernel fragment under GCC with
`-Wall -Wextra -Werror` against idealized primitives. Both outputs, both arms,
all 10,373 slots match independent Python oracle. Actual int32 Sub/mask
behavior and CANN compilation remain unverified. No NPU was used.
