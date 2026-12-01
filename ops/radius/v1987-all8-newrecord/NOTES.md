# v1987-all8-newrecord

- Base: `ops/radius/v1982-all8-record` (which hit c4=458.3us record, c6=299.2us)
- Exact 3 surgical fixes:
  1. Add missing `V_MTE2(0)` in `RadiusUbDirect` point DMA loop (proven in v1986 to fix the 50% corruption WA -> 8/8 Pass prec=1.0), keeping v1982 512->2048 early-exit ladder (299us vs v1986 972us).
  2. Add `PipeBarrier<PIPE_ALL>()` at end of each group in `RadiusUbDirect`.
  3. Restrict `canB` in `RadiusCellExactFast` to `DD==2` (locks in c4=458.3us AND c5=214.8us).
- sid = 未发
