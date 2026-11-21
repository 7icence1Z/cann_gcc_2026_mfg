#!/bin/bash
# _build.sh -- build.sh + private install into builds/fixpipe/install.
# Meant to be launched detached (_rig.py build waits for build.done).
set +e
B=/workspace/dsh/builds/fixpipe
LOG=$B/build.log
source /usr/local/Ascend/ascend-toolkit/set_env.sh
cd "$B/proj" || exit 2
bash build.sh > "$LOG" 2>&1
echo "BUILD_RC=$?" >> "$LOG"
RUN=$(ls "$B"/proj/build_out/custom_opp_*.run 2>/dev/null | head -1)
echo "RUN_PKG=$RUN" >> "$LOG"
if [ -n "$RUN" ]; then
    rm -rf "$B/install"
    bash "$RUN" --quiet --nox11 --install-path="$B/install" > "$B/inst.log" 2>&1
    echo "INSTALL_RC=$?" >> "$LOG"
fi
tail -30 "$LOG" > "$B/build.tail" 2>&1
touch "$B/build.done"
