# S2 impl progress

- [x] S2-a: read DESIGN.md §8-§11 (function-level spec), locate 4 functions
- [x] S2-b: build ops/radius/v1012-cellcmpt2 (S2 alone) — kernel md5 D0FDF1A467C8CE278AD042CDC3D7D9D7 / 136 183 B
- [x] S2-c: build ops/radius/v1013-cellcmpt3 (S1+S2) — kernel md5 C93A547C0D7A37438D347B7BB9FF8C77 / 136 879 B
- [x] gates both packages: cells 8/8 · vec 29/29 · golden 8/8 逐字节 · prefire 0err/0warn · lint OK
- [x] coverage: mutation test (build/s2impl/cover_mut.py) — 7/8 cases really run new branch; k8 exits at pre-existing gate
- [x] NOTES.md for both packages (UB offset ledger + pre-registered falsification)
- generation: build/s2impl/patch_s2.py (line-range splice from v1010; --variant via COMPACT_*)
