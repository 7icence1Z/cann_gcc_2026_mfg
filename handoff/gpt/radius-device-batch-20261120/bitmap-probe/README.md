# Bitmap / original-j GatherMask: local 910B3 gate, not a Radius submission

This developer-lab probe extends the pinned r4_03 harness, not the competition
v373 package. Its only question is whether the device can form D=2 cached
packed-axis bitmaps, intersect them and a tail mask with repeated in-place
uint32 And, then compact the original local j in exact ascending order.
It does not test rounded cut selection, true radius semantics, production UB
pressure, cross-tile ordering, empty-slot contract, or speed.

From a checkout that contains the base source, with CANN 9.2.1 aarch64, a
local 910B3 and the same msopgen/install environment as r4_03:

```bash
BASE=$(mktemp /tmp/r4_03-bitmap-base.XXXXXXXX)
OUT=$(mktemp /tmp/r4_03-bitmap-mode23.XXXXXXXX)
git show 1d10ff32e3e2586f877a3eb029c3633d707a6e03:build/devlab/research/c4/r4_03_packprobe.sh >"$BASE"
python3 -B /path/to/gen_probe.py "$BASE" "$OUT"
bash -n "$OUT"
TMPDIR=/tmp bash "$OUT"
```

No source overwrite or main/branch change. The probe builds and installs
a custom OPP under a fresh temp directory printed as BITMAP_WORKDIR; only
the harness inherits that installation path. Keep its build.log and inst.log
if something fails. The inherited harness selects the first available ACL
device 0..7; use only an allocated device in an appropriately isolated session.
The patch is for code review; use the generator to check exact source.

- Cases 0/1/2 reuse the same 4 distinct masks at 2048/1979/64 valid lanes.
  c0/c1 are independent periodic integer-exact coordinates; lane-valid length
  is separate from the vector span, which is always 2048. Case 3 is full and
  case 4 empty to isolate gather coverage/no-hit behavior from repeated AND.
- Pass: one exact line `BITMAP_BITEXACT cases=5 counts=513,496,15,2048,0` and
  exit 0. The driver checks count and every original index (and every diagnostic
  sentinel) in both outputs; prefill -2 catches a skipped kernel.
- If false: compile/runtime failure, or `BITMAP_FAIL case=... slot=...`.
  Combined cases fail with full/empty good: isolate cached comparisons/AND
  chain or tail. All masks fail: first verify 2048-lane CompareScalar/GatherMask
  coverage. Slot 0 is the count; slots >0 must preserve exact original order.
  No claim for exact root cause from one mismatch. Do not ship or spend a slot
  on an integration unless this first gate passes.

Cloud checks: pinned blob verified, generator, generated `bash -n`, host mock
with g++ `-Wall -Wextra -Werror` and independent oracle 5×2049 slots bit-exact.
Host mock implements the assumed primitive behavior; it cannot verify CANN
compilation, mask layout, device scheduling, or performance. No NPU used.
