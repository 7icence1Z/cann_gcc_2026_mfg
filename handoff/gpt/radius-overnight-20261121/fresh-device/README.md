# 910B3 first run: don't reuse a stale Radius driver

This replaces only the compile-and-run boundary in r6_17_run.sh. The old
pipeline to head reports the final stage's status; after compiler failure
it can invoke a previous executable. The old trailing echo also loses
the driver's return code. This isolated wrapper is mock-tested, not run
on CANN or a device. It does not install, reserve, authenticate, submit,
or choose a timing boundary.

## On an already authorized instance

1. Record npu-smi info and the driver/toolkit/bisheng versions. Official
   CANNLab documents single-card 910B3 under cann_9.0.0_py3.11-A2-arm:
   https://gitcode.com/cann/cann-learning-hub/blob/master/docs/CANNLab_env_experience_guide.md
   Don't assume old DevLab absolute paths or compare absolute times across
   9.0.0 and 9.2.1.
2. Build the pinned complete v464 package with the selected toolkit.
   Require build and install exit 0. For a user-writable install, see
   Huawei's custom-op deployment guide before setting its install prefix.
   Use a fresh prefix and source that toolkit's set_env and the installed
   vendor's set_env.bash. Do not fall back to a system copy of Radius.
3. Use explicit paths, with absolute input paths because the driver runs
   in a fresh result directory. CANNAARCH is the toolkit directory with
   include/ and lib64/; CUSTOM_VENDOR is the installed custom vendor
   directory with op_api/include and op_api/lib.
   
       PACKAGE_FILE=/abs/package.run bash fresh_run.sh \
         "$CANNAARCH" "$CUSTOM_VENDOR" /abs/driver.cpp /abs/results \
         20 64 5800 1210 "$HITS"

   Only use these shape arguments with the existing driver interface and
   matching D/dtype/fixture; they are not a reconstruction of Judge data.
   PACKAGE_FILE controls a manifest hash only, not installed identity.
   Driver_RC0 is not correctness, no benchmark number is promoted by the
   wrapper. Check installed provenance and both complete output rows
   against the reference before extracting exact named timing fields.
4. First collect A/A on the same warmed complete package, fixed fixture
   and clock boundary, paired by time. Retain all blocks; don't pool host
   wall and device-task durations. Use that to decide the minimum credible
   candidate delta before any schedule-mode or resource A/B.
5. Stop on any compile/install/runtime/readback failure, ambiguous timing
   labels or missing full two-row oracle. No Judge probe is implied.

`bash selftest.sh` verifies successful mock output, compiler exit 7,
compiler exit 0 without executable and driver exit 9 even though the
driver printed a plausible timing line. Every invocation has a unique
directory. The mock does not test NPU/toolkit compatibility.
