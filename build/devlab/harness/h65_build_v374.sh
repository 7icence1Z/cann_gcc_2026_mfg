#!/bin/bash
# h65 — build a variant whose sources are ALREADY uploaded to variants/<name>/pkg.tar.gz.
#   usage (remote):  VAR_ROOT=/workspace/dsh/variants/<name> bash h65_build_any.sh
export VAR_ROOT=/workspace/dsh/variants/v374-vecidx
bash /workspace/dsh/scripts/h61_build_real.sh
