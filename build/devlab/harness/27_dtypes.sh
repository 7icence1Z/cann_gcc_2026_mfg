#!/bin/bash
# 27 — valid dtype/format strings for the msopgen IR json
set +e
MS=/usr/local/Ascend/cann-9.2.1/python/site-packages/msopgen
python3 - <<'PY'
import json
d = json.load(open("/usr/local/Ascend/cann-9.2.1/python/site-packages/msopgen/config/transform.json"))
m = d.get("INPUT_OUTPUT_DTYPE_MAP", {})
print("INPUT_OUTPUT_DTYPE_MAP keys:", list(m.keys()))
print("first value sample:", list(m.items())[:3])
for k in ("DTYPES", "DTYPE_LIST", "IR_DTYPE_LIST"):
    if k in d: print(k, "=", d[k])
print("all top keys:", list(d.keys()))
PY
