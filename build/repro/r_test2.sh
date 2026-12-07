#!/bin/bash
cd /workspace/dsh/wr/ab
echo "== v574 =="
bash ab2.sh run5 v574 c4like v574 3 2>/dev/null | grep -E "RUN|TIMING|kernel md5"
echo "== bd592 =="
bash ab2.sh run5 bd592 c4like bd592 3 2>/dev/null | grep -E "RUN|TIMING|kernel md5|BDENV|RADIM|RDIM"
echo "== bd592 + RADIUS_RDIM=20 =="
RADIUS_RDIM=20 bash ab2.sh run5 bd592 c4like bd592 3 2>/dev/null | grep -E "RUN|TIMING|BDENV|RDIM"
echo DONE
