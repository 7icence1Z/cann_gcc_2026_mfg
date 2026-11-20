#!/bin/bash
echo '== A1k dir =='; ls -l /workspace/dsh/c2/absweep/A1k/ 2>&1
echo '== A1kK4 dir =='; ls -l /workspace/dsh/c2/absweep/A1kK4/ 2>&1
echo '== r.txt =='; cat /workspace/dsh/c2/absweep/A1k/r.txt 2>&1
echo '== driver3 strings for golden =='; strings /workspace/dsh/c2/driver3 2>/dev/null | grep -iE 'golden|expect|ref\.|\\.txt|\\.bin' | head -20
