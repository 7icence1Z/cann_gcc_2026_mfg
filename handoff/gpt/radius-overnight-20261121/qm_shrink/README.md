# v501 query allocation: use actual owned range
Independent capacity-only variant. Pinned kernel blob `147880f1feb4d3c161d941279cbca2f816b72702`. Run `python3 -B shrink.py radius.cpp candidate.cpp`; expected candidate blob `92de1980671755dae787a04d2e90c15b9a9db6a3`.

Only changes `QM`: clamp actual `qs1-qs0` to [1,512]. For fewer than 512 owned queries the old loop had exactly one chunk, and changing the increment to the exact span still yields exactly one chunk of the same size. Longer calls keep 512. This includes disjoint partial ownership ranges, not assumed m/blockDim. Five tensor declarations and their separately 64-byte aligned offsets continue to use that same QM. No output mechanism, host, API, pipe ordering or distance logic changes.

Per-core saved bytes = (4 for D2; 5 for D3) × [2048 − 64×ceil(QM/16)]. At 31: 7680 B D2, 9600 B D3. Stock 29/29 and 50 independent two-row comparisons with traces verifying address differences, D2/D3 FP32/FP16, NB512/NB2048, 1/4 owners and 513-query tail passed. Re-run with `python3 -B check.py /path/to/04_sandbox radius.cpp`.

No CANN compile/device timing. The new variable offsets may change codegen even though scan work is unchanged. Carry only if the low-nq capacity unlocks a separately worthwhile algorithm; do not spend a Judge slot on capacity by itself. Not coupled to the other variants.
