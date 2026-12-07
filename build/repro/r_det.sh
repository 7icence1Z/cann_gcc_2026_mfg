#!/bin/bash
bash /workspace/dsh/repro/r_pilot.sh 3 > /workspace/dsh/repro/rp.log 2>&1
echo "RC=$?" >> /workspace/dsh/repro/rp.log
