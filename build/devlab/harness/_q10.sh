echo '=== driver2.cpp: how is the timing loop written? (warmup? first-call discard?) ==='
grep -nE 'warm|reps|aclrtSynchronizeStream|chrono|TIMING|median|for *\(' /workspace/dsh/bin/driver2.cpp | cut -c1-200 | head -40
