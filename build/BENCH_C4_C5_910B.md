# c4/c5 real-910B benchmark evidence — 2026-12-06

## Current result

**Real hardware was exercised, but no valid correctness or speedup result was obtained.** All four 40-AIV scratch packages compiled and installed under **CANN 9.2.1**. The clamped v2597 baseline produced **ACL 507035 vector exceptions** on c4 at both m=20480 and m=7585. Candidates and the unclamped control failed to finish bounded diagnostics. **No mismatches=0 or real µs speedup is claimed. NPU_FREE was verified at this task's final handoff (AICore=0, no running NPU processes); current occupancy is UNKNOWN following a later agent batch and authentication outage.**

Post-handoff channel self-test `python -X utf8 -B build/devlab9502.py run "echo hi" 30` failed with `checkStatus 无 ideRequestUrl: {"code":401,"msg":"身份认证失败"}`. This later authentication failure does **not** explain the saved 25-second diagnostics: remote `subprocess.run(['timeout','-k','3','25',...])` recorded actual **process returncode124** in remote JSON, and those logs/JSON were successfully fetched before the channel expired. The earlier full-size matrix's **HTTP504** was a separate gateway event. Agent v2607 acknowledged and withdrew its initial speculation conflating these failures.

After this task released the NPU, v2607 reports starting a new guarded 16-run attribution batch; its current state cannot be verified while authentication fails. On restored access, inspect active drivers and `/workspace/run_9502/logs/q_attr2.log` for `ATTR_DONE` before further NPU work.

## Final real-NPU isolation results

All diagnostics use K=64, single batch, reps=3, `timeout -k 3 25`. Small-query fixtures are exact prefixes of the original independent fixtures, with reference output planes correctly re-sliced.

| Shape | Package | AIV topology | Process status | NPU status / exact mismatch | Valid kernel µs |
|---|---|---:|---|---|---|
| c4 n=m=20480, D2 FP32, r=0.1 | v2597-c3vec | 40 | Exit 1 | ACL **507035**, verify=SKIP, mismatches=-1/0 | None |
| c4 n=m=20480, D2 FP32, r=0.1 | v2599-c4cellub | 40 | Stalled under 90-second guard; matrix stopped | No output available | None |
| c5 n=60000,m=1515,D3 FP16,r=0.5 | v2597-c3vec | 40 | **124: 25s timeout** | No output; mismatch count unavailable | None |
| c5 n=60000,m=1515,D3 FP16,r=0.5 | v2606-c5fast | 40 | **124: 25s timeout** | No output; mismatch count unavailable | None |
| c4 n=20480,m=7585,D2 FP32,r=0.1 | v2597-c3vec | 40 | Exit 1 | ACL **507035**, verify=SKIP, mismatches=-1/0 | None |
| c4 n=20480,m=7585,D2 FP32,r=0.1 | v2599-c4cellub | 40 | **124: 25s timeout** | No output; mismatch count unavailable | None |
| c4 n=20480,m=7585,D2 FP32,r=0.1 | exact-source v2597 control | Unclamped, up to48 | **124: 25s timeout** | No output; mismatch count unavailable | None |

The full-size three-density A/B could not be completed after the initial sparse failure. **No v2571/v2599 exact-match comparison or baseline/candidate timing ratio was established.** Dense/medium fixtures are prepared, but they are not claimed as device-verified.

Evidence: [short_summary.json](bench_c4c5_tmp/results/short_summary.json), [diagnostic run log](bench_c4c5_tmp/logs/short_main.log), [c4 clamped baseline error](bench_c4c5_tmp/logs/short_v2597-c3vec_c4small.log), [initial full-size baseline error](bench_c4c5_tmp/logs/bench.log), [final idle NPU evidence](bench_c4c5_tmp/logs/final_device.txt).

What the isolation establishes: reducing c4 m from20480 to7585 does **not** remove the baseline vector exception. What it does **not** establish: that 40-AIV SyncAll is the sole cause, that a candidate is incorrect, or that the device was unaffected by earlier failures. The unclamped control also timed out, and later contexts may be affected by preceding vector exceptions. Proper device recovery plus a known-clean control is required before interpreting further candidate tests.

Full driver inspection found **no hardcoded output cap or fixed m/n assumption**: output allocation is `bref.size()`, output tensor shape is `2*m*K` int64, and reference comparison count is `bref.size()/8`. The newly built unclamped control uses exactly the requested local v2597 kernel MD5 **20146f360e3e88ad00181a2aca9a1c96**, with only the host clamp removed. Existing remote `src_v2597` instead has kernel MD5 **778c7de7c6f2b042fab73d5da48f3b95**; that different existing package was deliberately not used as the control.

The old PIDs107353/107728 were already absent when the authorized cleanup rechecked them; no signal was delivered to a live old PID. The task's own stalled matrix parent and child were terminated; all five short diagnostics finished under guards. Final `npu-smi` showed **AICore0, no running processes**, and process inspection found no driver/short_diag remaining. Health=Alarm remains a board flag.

Remote sandbox: `/tmp/bench_c4c5_40aiv/`. Local preparation and raw evidence: [bench_c4c5_tmp](bench_c4c5_tmp/). Existing variant directories were not modified.

## Hardware and compiler

- `npu-smi info -l`: **Total Count=1**, physical **NPU 2**, chip **910B2**; only `/dev/davinci2` is exposed (logical device 0).
- Initial `npu-smi info`: **Health=Alarm**, AICore=99%, driver processes **107353** and **107728**. Those existing other-agent processes still occupied the board after CPU compilation completed. No competing kernel was launched by this benchmark.
- Recheck at **2026-12-06 15:40 CST**, after v2608 owner reported finished: exact PIDs **107353 / 107728 remain orphaned (`PPID=1`)**, both **`STAT=Rl` (running, not D-state)**, CPU C=99%, elapsed **34:48 / 33:45**. `ps -fp 107353 107728` identifies both as old `driver3 ... u_c1 fp32 ... reps=5`; no other driver/uab/bench owner was visible. `npu-smi` still lists both, **AICore=100%**, Health=Alarm. Benchmark remains deferred; neither old process was killed by this task.
- Lead clarified that initial skip-NPU2 instruction was its mistaken allocation assumption and explicitly authorized logical device 0 once idle. Other agents' processes were not killed or modified.
- Installed toolkit is **CANN 9.2.1**, proven by `/usr/local/Ascend/cann-9.2.1/aarch64-linux/ascend_toolkit_install.info`; `ascend-toolkit/latest` resolves there. **CANN 9.0 validation is not available and must not be inferred.**
- Target generated package: `ai_core-ascend910b3` / compiled Ascend910B kernel.

## 40-AIV topology

For all four scratch copies, the sole source modification is immediately after `int32_t num_cores_aiv = platform.GetCoreNumAiv();`:

```cpp
if (num_cores_aiv > 40) num_cores_aiv = 40;
```

This occurs BEFORE host `USE_CSR` selection and BEFORE blockDim selection. It therefore enables the exact 40-AIV paths instead of silently timing the 48-AIV fallback. v2571 is clamped too, making the lineage comparison fair. Original and scratch MD5s are in [manifest.json](bench_c4c5_tmp/manifest.json).

## Compilation results

| Package (all scratch 40-AIV) | Generate | CANN 9.2.1 build | Install | AICore unsigned↔float diagnostics | Literal zero warnings | CANN 9.0 |
|---|---:|---:|---:|---|---|---|
| v2571-yub | 0 | 0 | 0 | None | NO; generic SDK/CMake warnings | UNVERIFIED |
| v2597-c3vec | 0 | 0 | 0 | None | NO; generic SDK/CMake warnings | UNVERIFIED |
| v2599-c4cellub | 0 | 0 | 0 | None | NO; generic SDK/CMake warnings | UNVERIFIED |
| v2606-c5fast | 0 | 0 | 0 | None | NO; generic SDK/CMake warnings | UNVERIFIED |

All builds finished 2026-12-06 07:18:38–07:20:37 UTC. Raw [build_all.log](bench_c4c5_tmp/logs/build_all.log) records every return code.

Warnings are real and not hidden: generated CMake reports unused variables `ASCEND_PACK_SHARED_LIBRARY`, `CMAKE_CROSS_PLATFORM_COMPILER`, `ENABLE_TEST`, plus developer-policy warnings; CANN headers emit deprecation pragma notes for `ge_error_codes.h` and `ge_api_types.h`. No candidate-specific `warning:` or `error:` AICore diagnostic occurred. Detailed logs: [v2571](bench_c4c5_tmp/inst/v2571-yub/logs/build.log), [v2597](bench_c4c5_tmp/inst/v2597-c3vec/logs/build.log), [v2599](bench_c4c5_tmp/inst/v2599-c4cellub/logs/build.log), [v2606](bench_c4c5_tmp/inst/v2606-c5fast/logs/build.log).

## Independent three-density fixtures

Continuous uniform coordinates; seed=20261206, independent x/y, single batch, K=64. c4: n=m=20480, D=2, FP32, uniform [0,4.1]^2. c5: n=60000, m=5120, D=3, FP16, uniform [0,10]^3 **rounded to FP16 before reference computation**. Golden uses explicit FP32 subtract/multiply/per-axis accumulation and inclusive d²≤r², first-K ascending original index, planar int64 output with -1 padding.

| Case | Density | r | Mean raw hits/query | Min–max raw hits | Queries with ≥64 hits |
|---|---|---:|---:|---|---:|
| c4 | sparse | 0.1 | 37.4591 | 7–63 | 0% |
| c4 | medium | 0.126 | 59.1738 | 16–87 | 33.7256% |
| c4 | dense | 2.0 | 9548.5241 | 3907–15385 | 100% |
| c5 | sparse | 0.5 | 29.6393 | 4–56 | 0% |
| c5 | medium | 0.635 | 59.7621 | 15–96 | 40.8203% |
| c5 | dense | 2.0 | 1592.1289 | 428–2125 | 100% |

The sparse/medium fixtures are genuinely distinct, not a 0.5-grid collision. See [meta.json](bench_c4c5_tmp/fix/meta.json), [generation log](bench_c4c5_tmp/logs/generate.log), [generator](bench_c4c5_tmp/generate.py).

## NPU matrix — not yet run

| Case / r | Reference | Candidate | Exact NPU mismatch | Baseline µs | Candidate µs | Speedup |
|---|---|---|---|---|---|---|
| c4 / 0.1 | v2597 and v2571 | v2599 | UNVERIFIED | — | — | — |
| c4 / 0.126 | v2597 and v2571 | v2599 | UNVERIFIED | — | — | — |
| c4 / 2.0 | v2597 and v2571 | v2599 | UNVERIFIED | — | — | — |
| c5 / 0.5 | v2597 | v2606 | UNVERIFIED | — | — | — |
| c5 / 0.635 | v2597 | v2606 | UNVERIFIED | — | — | — |
| c5 / 2.0 | v2597 | v2606 | UNVERIFIED | — | — | — |

Prepared [bench.sh](bench_c4c5_tmp/bench.sh) uses reps=3, two back-to-back rounds, ACL synchronized event timing after 5 warmup launches, `timeout -k 5 90` per process, explicit selected package path and printed library resolution, and full int64 output capture for direct A/B comparison. Launch only after no other NPU owner is active. A process timeout bounds the runner, not a guarantee that a wedged hardware kernel can recover.

Scope limitation: this is a targeted real-hardware matrix, not a full boundary/adversarial semantic test suite, and 40 active AIVs on 910B2 is not a claim of identical 910B4 microarchitecture or judge performance.

Required repository-wide `python -B handoff/gpt/tools/check_scope.py --check` returned **FAIL**, reporting the stale snapshot's branch expectation (`overnight/radius-overnight-1121` versus current `main`) and 21,333 existing workspace differences. This task did not change branches or run any git write command. A task-specific MD5 recheck of all **16 original package files** against the pre-upload manifest found **zero changed originals**; report control-character check passed. The global scope failure is not claimed as SCOPE OK.
