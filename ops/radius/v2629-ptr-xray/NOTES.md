# v2629-ptr-xray

- Parent: `v2622-p0-dynd` (output-identical; only adds kernel-side `bid==0` spin ruler).
- Purpose: Read exact `ptr_x`/`ptr_y` endpoint predicates on judge c1-c8 in 1 shot without changing any output byte:
  - bit0 (1): `px[0] != 0`
  - bit1 (2): `px[bx] != n`
  - bit2 (4): `px[bx] < n`
  - bit3 (8): `py[0] != 0`
  - bit4 (16): `py[by] != m`
  - bit5 (32): `by > bx`
  - bit6 (64): `bx > by`
  - bit7 (128): calibration baseline (always 1)
- `iters = w * 60000` (~146 us per weight).
- sid: pending
