#!/bin/bash
# /workspace/dsh/bin/npu.sh — the NPU timing lock.  Source it before ANY timed run:
#
#     source /workspace/dsh/bin/npu.sh
#     npu_acquire my-job-name      || exit 1     # blocks until the device is ours
#     npu_fp                                     # one fingerprint line (for the TSV)
#     ... run the driver ...
#     npu_release
#
# Why: the 910B3 is shared by every agent on this box.  A concurrent sweep moves
# `median_us` by more than the few-us differences an A/B is trying to resolve.
# `mkdir` is atomic on Linux, so directory-as-mutex needs no extra tools.
NPU_LOCK=${NPU_LOCK:-/workspace/dsh/npu.lock}

npu_acquire() {
    local tag=${1:-?}
    local me="$$|$(date +%s)|$tag"
    local waited=0
    while :; do
        if mkdir "$NPU_LOCK" 2>/dev/null; then
            echo "$me" > "$NPU_LOCK/owner"
            echo "[npu] ACQUIRED tag=$tag pid=$$ waited=${waited}s at $(date +%H:%M:%S)"
            return 0
        fi
        local owner ot now
        owner=$(cat "$NPU_LOCK/owner" 2>/dev/null)
        ot=$(echo "$owner" | cut -d'|' -f2)
        now=$(date +%s)
        if [ -n "$ot" ] && [ $((now - ot)) -gt 1200 ]; then
            echo "[npu] STALE lock (${ot}, >1200s) owner=$owner -> reclaiming"
            rm -rf "$NPU_LOCK"
            continue
        fi
        [ $((waited % 30)) -eq 0 ] && echo "[npu] waiting for lock, held by ${owner:-?} (${waited}s)"
        sleep 5
        waited=$((waited + 5))
        if [ $waited -ge 1800 ]; then
            echo "[npu] TIMEOUT after 1800s waiting for lock"
            return 1
        fi
    done
}

npu_release() {
    [ -d "$NPU_LOCK" ] && rm -rf "$NPU_LOCK" && echo "[npu] released $(date +%H:%M:%S)"
    return 0
}

# One line of environment fingerprint.  Two arms of an A/B must have close fingerprints,
# otherwise the reading is void and gets re-run.
npu_fp() {
    local load chip
    load=$(cut -d' ' -f1-3 /proc/loadavg)
    # ALWAYS wrap npu-smi in `timeout`: it walks the process table and blocks when the
    # device has a process starting/tearing down.  A timing script must never wedge here.
    chip=$(timeout 10 npu-smi info 2>/dev/null | grep -E '^\| 0 +\| ' | head -1 | tr -s ' ')
    echo "FP t=$(date +%H:%M:%S) load=${load} lock=$([ -d "$NPU_LOCK" ] && echo held || echo free) chip=${chip:-?}"
}

# Refuse to run if we do not hold the lock (fail closed, so a forgotten acquire cannot
# silently produce a contended reading).
npu_require() {
    if [ ! -d "$NPU_LOCK" ]; then
        echo "[npu] ERROR: lock not held — run npu_acquire first"
        return 1
    fi
    return 0
}
