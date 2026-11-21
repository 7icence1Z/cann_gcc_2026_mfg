# First FP16 D2 correctness replay

The old r6_13/r6_17 host builds ACL_FLOAT input; matching n/K does not
exercise the v464 FP16 branch. This differs only at the device harness.
No alternative operator algorithm, submission or NPU run is included.

Take h70_shared_driver.sh from repository commit
a127463622fac18607652ef0d715f4176d5d12a7 (build/devlab/harness/).
The generator reads the pinned C++ heredoc and validates its hash. It
does not execute the old shell or assume its absolute paths.

    python3 -B seam_fixture.py /abs/fixture
    python3 -B harden_h70.py /abs/h70_shared_driver.sh /abs/driver.cpp
    bash ../fresh_run.sh "$CANNAARCH" "$CUSTOM_VENDOR" /abs/driver.cpp /abs/results \
      240 64 5800 2 0.25 0 /abs/fixture fp16

Use only on an authorized instance with complete v464 package provenance.
Verify the printed loaded aclnn library and that verified_out.bin matches
ref.bin via cmp. Reps=0 is validation only. Use e.g. 20 for within-image A/A
after validation; each named stream_event_us is an event interval, not task
time or Judge time. Correctness validation primes INT64_MIN after all
warmups and before one untimed launch; no sentinel writes in timed samples.
This does not guarantee every timed invocation independently wrote all
slots; do not use timings to prove correctness. The h70 flat output
descriptor is kept unchanged; its two logical rows are both verified.

Synthetic X tile seam/gather case, not a guessed hidden shape or a
performance proxy. Exact input/output byte counts and hashes are in
seam-fixture.log. 5504 valid and 9856 pad slots per row, 16 Kth hits in
tile three and q0 retains 2047/2048/4095/4096. This does not exercise
every output-ownership seam or early query retirement.

    python3 -B selftest_h70.py /abs/h70_shared_driver.sh

The actual generated C++ compiles/runs with a host mock and rejects a
warmup error, stale output, one row unwritten, event failure, zero timing,
wrong dtype, and empty reference. No real CANN compile/ABI run yet.
