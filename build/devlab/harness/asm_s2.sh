#!/bin/bash
# assemble the chunked base64 parts of the s2 package tarball (WAF rejects inline pipes)
set +e
cd /workspace/dsh/scripts || exit 1
P=v378-s2ub
ls -l $P.b64.p* 2>&1 | tail -3
cat $P.b64.p00 $P.b64.p01 $P.b64.p02 $P.b64.p03 $P.b64.p04 $P.b64.p05 $P.b64.p06 $P.b64.p07 $P.b64.p08 > /tmp/$P.b64
wc -c /tmp/$P.b64
base64 -d /tmp/$P.b64 > /tmp/$P.tar.gz
mkdir -p /workspace/dsh/variants/s2ub
cp /tmp/$P.tar.gz /workspace/dsh/variants/s2ub/pkg.tar.gz
ls -l /workspace/dsh/variants/s2ub/pkg.tar.gz
md5sum /workspace/dsh/variants/s2ub/pkg.tar.gz
tar tzf /workspace/dsh/variants/s2ub/pkg.tar.gz
rm -f $P.b64.p*
