#!/bin/bash
# c4b.sh -- build c4cellub on 9502 and show the tail of the progress file
set +e
cd /workspace/run_9502
rm -f logs/build_c4cellub.done
bash build.sh /workspace/run_9502/src_c4cellub c4cellub
tail -20 logs/build_c4cellub.progress
echo BUILD_DONE_MARKER
