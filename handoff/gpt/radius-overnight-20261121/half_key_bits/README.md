# Exact signed half-cell keys: integer implementation and CPU certificate

This isolates the riskiest part of the candidate-list build. It is not a new Radius kernel and has not been compiled with CANN. Rebuild:
```
g++ -O2 -std=c++17 -Wall -Wextra -Werror -fsanitize=undefined -fno-sanitize-recover=undefined test.cpp -o /tmp/radius-half-key-check
/tmp/radius-half-key-check
```

- For normal positive binary32 r² with unbiased exponent k, choose e=floor(k/2)+1, since 2^(2e) must strictly exceed the stored r². Reject e>63, nonfinite, negative, zero and subnormal r². No host parameter or tiling ABI change needed in the future.
- A normal x is (significand)×2^(E−23); shifted integer mantissa yields truncated magnitude, and a nonzero discarded remainder decrements negative floor by one. Guard abs(x/2^e)≤2^20 before narrowing; no shifts outside [3,23]. Subnormal nonzero negative x floors to -1, and negative zero floors to 0. This does not require a floating Cast, software floor, or an assumption about underflow mode. Input raw binary32 bits must be preserved when reading; if target loses them before conversion, fallback before using those candidate lists. Packed half-key tables must never use C signed truncation for negative q nominal cells.
- 2,005,842 keys compared with exact binary64 power-of-two scaling and floor; 2,048 r² tests, including equality at dyadic squares and extremes; all match. Re-run after any inlining rewrite.

## Single-variable hardware admission recipe (not run)
Off Judge, on explicit synthetic N5700/M256/r6 plus the one-cluster negative control from the previous handoff, compare three separate retained code variants: A only streams resident point/query buffers; B adds exact key and two axis-table reads/intersection, keeping the same output protocol; C also emits ordered candidate IDs into a dedicated microbenchmark scratch. For each, store externally checked per-owner checksum/ID stream through normal measurement output, never use a dead register or alter operator result to observe activation. Check compile/disassembly for actual loads and conversion and exact CPU parity before timing. A/B isolates lookup; B/C isolates compact append, with both including their normal setup. On the same uninstrumented synthetic input, compare full v501 and the intended target before promoting. Kill early if measured table/key+candidate build already exceeds realistic removable scan time. The r=6 40-owner replay can need 5700 point keys and up to 11177 mask reads per owner; they are not free even when the compressed lists are tiny. Cluster saves no refinement work and should not be an active deployment case. No claim of any measured cycles here.
