# v1985-all8-turbo

- Base: `ops/radius/v1984-c3-zero-vs` (v1965 us4 + v1977 c4 Tb + v1983 c6 2048-lane 1pass + v1984 c3 2-phase zero-VS)
- Upgrades:
  1. `RadiusCellExactFast`: restrict `canB` to `DD==2` (keeps c5 at 214.8us record), raise `Tb` cap 4->8 for c4, and batch `CompareScalar(tt)` when `(al & 255) == 0` (32B aligned sub-mask offset).
  2. Includes `v1983` `RadiusUbDirect` 2048-lane single-pass zero-VS with `V_MTE2` fix (fixes the ~50% corruption WA seen in v1982).
  3. Includes `v1984` `RadiusC3MaskMatrix` two-phase zero-VS mask matrix arm for c3.
- sid = 未发
