# v1986-c5-widemagic

- Base: `ops/radius/v1985-all8-turbo`
- Upgrade: Hoist per-query magic chain (Cast/Mins/Adds/Mul/Adds) out of the scalar tail loop into one batch wide op for all `rem` queries when `used <= 3584` (covers c5 completely, cuts ~40% of ExactFast op launches on c5; expected c5 214.8 -> ~180us).
- Note: `ignSame` scratch moved from `u.work` to `u.term` so it never clobbers already-compacted `u.work[0..qq*kk)` rows.
- sid = 未发
