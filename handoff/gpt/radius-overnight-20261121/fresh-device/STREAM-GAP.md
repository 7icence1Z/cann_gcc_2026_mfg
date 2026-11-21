# Host-cost probe: measurement boundary, not launch attribution

Reviewed overnight a1274636 (entry_hostcost.sh and PARADOX.md §12).
The new host probe still ignores status from WorkspaceSize/Radius and
compiles through head; compile failure or an earlier pre-existing driver
makes the median inadmissible. Repeated workspace queries also overwrite
the executor variable and may not have the same lifetime/cache policy as
the prebuilt repeatable executor. Treat fresh vs reused as a separate
comparison, not a known Judge execution mode.

## Distinguish the three clocks

Huawei documents aclrtRecordEvent as asynchronous, and
aclrtEventElapsedTime as the interval between recorded stream events.
An event interval can in principle contain a gap while the stream is
waiting for the host to enqueue the next command. Conversely, a backlog
can hide that same gap behind already queued device work. The 1:1 slope
is evidence that this local event interval sees the injected gap on
this stream, not that native host work accounts for a particular share
of the 9.163 µs on Judge. A flat slope alone does not prove the opposite.

Run python3 -B stream_gap.py for an exact illustrative schedule, not
hardware numbers. An unchanged 7 µs kernel with a 20 µs host gap after
e0 gives a 27 µs event interval if idle and 7 µs if there are 50 µs
of queued device work ahead of e0. A 20 µs gap before e0 increases wall
without changing the idle event span.

## Minimum useful control on the same verified complete package

- Keep device/fixture, output verification, executor lifecycle and clock
  recording fixed. Alternate full-call no delay, delay before e0, delay
  after e0 immediately before enqueue, in balanced order. Record actual
  delay, end-to-end wall, stream event interval and device task timestamp
  where profiling supplies it. Warm and synchronize at identical points.
- If after-e0 time moves by injected delay while task stays fixed and
  before-e0 affects only wall, the local event measurement is sensitive
  to submission gaps. If both event arms move, reject the clean timing
  split: queue state/instrumentation changed. If neither moves, only
  conclude no detected event sensitivity in this condition.
- Separately time checked calls to GetWorkspaceSize and Radius on host,
  label any cache and queue policy, and capture every return code. Always
  validate both output rows. Don't add independent medians or bridge
  local clocks to Judge without a matched, documented timing boundary.
- Whole-package source and produced artifact provenance must be pinned.
  If compiler or install failure occurs, do not allow an old driver to
  yield a result. Use the adjacent fresh_run.sh as the narrow runner, not
  as proof of correct outputs. No Judge submission.

Primary sources:
- https://www.hiascend.com/doc_center/source/en/CANNCommunityEdition/900/API/runtimeapi/aclcppdevg_03_0083.html
- https://www.hiascend.com/doc_center/source/en/CANNCommunityEdition/900/API/runtimeapi/aclcppdevg_03_0090.html
