#!/bin/bash
# _v414_cap2.sh <ds> <tag> — show what each arm actually wrote (first rows + value histogram)
set +e
B=/workspace/dsh/builds/v414-faith
H=/workspace/dsh/harness/v414-faith
DS=$1
TAG=$2
python3 - "$H/data_$DS" "$TAG" <<'PY'
import sys
import numpy as np
d, tag = sys.argv[1], sys.argv[2]
m, k = 190, 64
e = m * k
ref = np.fromfile(d + "/ref_%s.bin" % tag, dtype=np.int64).reshape(2, e)
for arm in ("A", "B"):
    a = np.fromfile(d + "/cap_%s_out.bin" % arm, dtype=np.int64).reshape(2, e)
    print("arm", arm, "row0 uniq<=8", a[0][:8].tolist(), "row1 uniq<=8", a[1][:8].tolist())
    print("   nnz", int((a != 0).sum()), "neg", int((a < 0).sum()),
          "per-row hits(0..4)", [int((a[0, i * k:(i + 1) * k] != -1).sum()) for i in range(5)])
print("ref  row0", ref[0][:8].tolist(), "row1", ref[1][:8].tolist(),
      "nnz", int((ref != 0).sum()), "neg", int((ref < 0).sum()))
PY
