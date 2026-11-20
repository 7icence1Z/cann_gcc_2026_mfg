#!/bin/bash
ls -l /workspace/dsh/c2/ | head -40
echo '== py/sh in c2 =='; ls /workspace/dsh/c2/*.py /workspace/dsh/c2/*.sh 2>/dev/null
echo '== tests =='; ls -l /workspace/dsh/c2/tests 2>/dev/null | head
echo '== oracle.log =='; cat /workspace/dsh/c2/absweep/A1k/oracle.log
