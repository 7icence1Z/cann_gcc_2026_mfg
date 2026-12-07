#!/bin/bash
npu-smi info
echo ===
python3 - <<'EOF'
import os, signal
for p in (83185,):
    try:
        os.kill(p, signal.SIGKILL)
        print("killed", p)
    except Exception as e:
        print("err", e)
EOF
sleep 3
npu-smi info
