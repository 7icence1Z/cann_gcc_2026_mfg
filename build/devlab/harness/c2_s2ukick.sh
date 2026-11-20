#!/bin/bash
# detach the s2ub build+install (it takes ~60-90 s; the port proxy kills calls > ~60 s)
set +e
S=/workspace/dsh/c2
mkdir -p $S/logs
rm -f $S/s2u.build.done
if [ ! -f /workspace/dsh/variants/s2ub/pkg.tar.gz ]; then echo "NO PKG TARBALL"; exit 1; fi
setsid nohup bash /workspace/dsh/scripts/c2_s2u.sh > $S/logs/s2_outer.log 2>&1 &
echo "kicked pid=$!"
sleep 4
cat $S/logs/s2u.progress 2>/dev/null
echo "--- abcfg.txt ---"
cat $S/abcfg.txt 2>/dev/null
echo "--- absweep tags ---"
ls $S/absweep 2>/dev/null | tr '\n' ' '
echo
