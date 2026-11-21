import io
import re

p = "build/devlab/idxrig/idxrig_k.cpp"
s = io.open(p, encoding="utf-8").read()

# Force the WHOLE 2048-lane result to be live: read four widely spaced lanes
# instead of one.  If bisheng was scalarising a single-lane consumer, this makes
# that impossible and the vector work can no longer be elided.
s = s.replace(
    "stamp += (uint32_t)selv + (uint32_t)sel.GetValue(0);",
    "stamp += (uint32_t)selv + (uint32_t)sel.GetValue(0) + (uint32_t)sel.GetValue(512)\n"
    "                     + (uint32_t)sel.GetValue(1024) + (uint32_t)sel.GetValue(2047);")
s = s.replace(
    "stamp += 1u + (uint32_t)mk.GetValue(0);",
    "stamp += 1u + (uint32_t)mk.GetValue(0) + (uint32_t)mk.GetValue(64)\n"
    "                     + (uint32_t)mk.GetValue(160) + (uint32_t)mk.GetValue(300);")
s = s.replace(
    "stamp += (uint32_t)(int32_t)d2t.GetValue(0);",
    "stamp += (uint32_t)(int32_t)d2t.GetValue(0) + (uint32_t)(int32_t)d2t.GetValue(512)\n"
    "                     + (uint32_t)(int32_t)d2t.GetValue(1024)\n"
    "                     + (uint32_t)(int32_t)d2t.GetValue(2047);")
s = s.replace(
    "stamp += (uint32_t)(int32_t)tt.GetValue(0);",
    "stamp += (uint32_t)(int32_t)tt.GetValue(0) + (uint32_t)(int32_t)tt.GetValue(512)\n"
    "                     + (uint32_t)(int32_t)tt.GetValue(1024)\n"
    "                     + (uint32_t)(int32_t)tt.GetValue(2047);")
io.open(p, "w", encoding="utf-8", newline="").write(s)
print("lane reads:", s.count("GetValue(512)"), s.count("GetValue(2047)"))
