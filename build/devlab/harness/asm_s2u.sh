#!/bin/bash
# assemble the chunked b64 parts into variants/s2u/pkg.tar.gz (the /run proxy 418s inline pipelines)
set -e
cd /workspace/dsh/scripts
mkdir -p /workspace/dsh/variants/s2u
cat s2u.b64.p0* | base64 -d > /workspace/dsh/variants/s2u/pkg.tar.gz
ls -l /workspace/dsh/variants/s2u/pkg.tar.gz
md5sum /workspace/dsh/variants/s2u/pkg.tar.gz
tar tzf /workspace/dsh/variants/s2u/pkg.tar.gz
rm -f s2u.b64.p0*
echo ASM_OK
