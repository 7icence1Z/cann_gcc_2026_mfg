# v2033b-us4-break5 (rebased from v2032b-csr-sortpool-fix)

- Parent: `ops/radius/v2032b-csr-sortpool-fix` (8/8 Pass, 37.89, sid `6b0c38fe85ad43bbe057f254`)
- Status: Ready for 23:09 submit window (sid: pending)
- Changes (ported cleanly from `v2033-us4-break5` onto the 37.89 record base):
  1. `op_host/radius.cpp`: E3 cost-model optimal `us_cap` (`B* = argmin_{B in [8,20]} c_blk*B + beta_q*ceil(m/B)`, `c_blk=0.10`, `beta_q=0.30/0.38`, margin `>= 0.30`) -> drops c2/c8 from 20 to ~9-10 blocks while keeping c1/c7 at 20 and ms cases unchanged.
  2. `op_kernel/radius.cpp`: `if constexpr (!USE_CSR && !SMALL_US)` around `RadiusTile4Scan` (fp32 & fp16), stripping ~11.4 KB `.text` from `SMALL_US=1`.
  3. `op_kernel/tiling_key_radius.h`: `ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY),` added to all 3 `ASCENDC_TPL_ARGS_SEL` blocks.
- Expected impact [UNVERIFIED]: c2 -0.6..-0.8 us, c8 -0.5..-0.7 us, c1/c7 control (~0 or slight win from AIV_ONLY), total +1.5..+2.0 pts (~39.5+).
