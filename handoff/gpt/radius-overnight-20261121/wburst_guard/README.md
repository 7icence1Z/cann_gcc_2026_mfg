# v514 / v516: preserve a positive query-loop increment for legal K > 4096

Pins: `v514-wburst` kernel `e76c030231b1d0b051559285e7ab75aad9570300`, `v516-qmhead` kernel `29b0c8be291d878a70a52a13313bfff2a181faa6`, from overnight commit `864e84939195c7b907f8165515e246c152704b13`. `data/statements.md:271` limits M×K≤4,000,000 but does not separately cap Radius K at 4096. The 4096 requirements in other tasks are irrelevant.

Both versions use `QM=min(512,4096/K)` for all positive K. For K≥4097, the loop increment at `qbase += QM` is zero and a nonempty dense call cannot complete. The counterexample is a legal single-batch D3 FP16 N256/M1 with K4097 (also K8192), which naturally bypasses the FP32 bucket arm. Change only the capacity admission:

```cpp
const int64_t qcap = (a.k > 0 && a.k <= 4096) ? ((int64_t)4096 / a.k) : GRID_QMAX;
```

Thus unsupported burst widths keep the original stride and fail the unchanged `nslot<=WSLOT` ownership gate. Within 1..4096 the source behavior is unchanged. This fix does not establish that smaller QM is a performance win: changing QM also repeats point staging across strips. Compare full-workload time only on an explicit fixture with actual branch/guard coverage.

Run `python3 -B guard.py ./pinned.cpp ./guarded.cpp` for either pin. `python3 -B check.py /path/to/04_sandbox ./v514.cpp ./v516.cpp` repeats the CPU reproduction. It stops an instrumented arm immediately when QM is 0 rather than hanging; 12 completing candidate/arm combinations match independent two-row output, with padding and ignore-self. No CANN, NPU, or Judge testing.
