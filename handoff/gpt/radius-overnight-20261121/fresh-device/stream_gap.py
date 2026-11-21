"""Logical counterexample, not an Ascend latency simulator."""
def row(gap, ready, position):
    # Host queues e0 at t=0 unless gap precedes e0, launches unchanged
    # work after the chosen host gap, and queues e1 immediately after launch.
    e0_sent = gap if position == "pre" else 0
    op_sent = gap
    e0_recorded = max(ready, e0_sent)
    kernel_start = max(e0_recorded, op_sent)
    end = kernel_start + 7
    return end - e0_recorded, end - kernel_start, end

for name,ready in [("idle",0),("queued",50)]:
    for place in ["pre","in"]:
        before=row(0,ready,place);after=row(20,ready,place)
        print(name,place,"(events,task,wall)",before,"->",after)
assert row(20,0,"in")== (27,7,27)
assert row(20,0,"pre")== (7,7,27)
assert row(20,50,"in")== (7,7,57)
print("PASS exact model counterexamples; no device timing")
