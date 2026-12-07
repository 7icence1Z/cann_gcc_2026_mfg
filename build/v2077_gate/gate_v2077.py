#!/usr/bin/env python3
"""40-thread bit-exact A/B gate for v2077-t12-combo (CSR Stage 5 + c3 Tile4Scan)."""
import importlib.util
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "build/v2077_gate"
OUT.mkdir(parents=True, exist_ok=True)

# Reuse v2076's gate loader pointed at v2077-t12-combo
g76_path = ROOT / "build/v2076_gate/gate_v2076_csr.py"
spec = importlib.util.spec_from_file_location("gate_v2076_csr", g76_path)
g76 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g76)

# Override targets to v2077-t12-combo
g76.OUT = OUT
g76.PKG = "v2077-t12-combo"
g76.KER = ROOT / "ops/radius" / g76.PKG / "op_kernel/radius.cpp"
g76.OUTD = "os.path.join(ROOT, 'build', 'v2077_gate', '_out')"
g76.PARENT = "v2076-c4c5-design-a"

# Run selected representative subset covering c4, c5, kW, tails, hot, ign, dense, sparse
args = sys.argv[1:]
if not args:
    args = [
        "A-c4-real-25757",
        "A-c4-sparse-25757",
        "A-c4-dense-25757",
        "A-c4-ign-25757",
        "A-c4-hot-25757",
        "A-c4-empty-r002",
        "A-c4-fullhit-k32",
        "c5-d3-f16-n61k",
        "kW-k17-n4k-m32k",
    ]
sys.argv = [sys.argv[0]] + args
g76.main()
