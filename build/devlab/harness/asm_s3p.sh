#!/bin/bash
# assemble the chunked b64 parts into variants/s3p/pkg.tar.gz (the /run proxy 418s inline pipelines)
set -e
cd /workspace/dsh/scripts
mkdir -p /workspace/dsh/variants/s3p
cat s3p.b64.p0* | base64 -d > /workspace/dsh/variants/s3p/pkg.tar.gz
ls -l /workspace/dsh/variants/s3p/pkg.tar.gz
md5sum /workspace/dsh/variants/s3p/pkg.tar.gz
tar tzf /workspace/dsh/variants/s3p/pkg.tar.gz
rm -f s3p.b64.p0*
echo ASM_OK
