#!/bin/bash
cd /workspace/dsh/wr/ab/tmpb64 || exit 1
ls c*.txt | wc -l
cat c*.txt > /tmp/b0.b64
base64 -d /tmp/b0.b64 > /workspace/dsh/wr/ab/vsrc/b0.cpp
md5sum /workspace/dsh/wr/ab/vsrc/b0.cpp
wc -c /workspace/dsh/wr/ab/vsrc/b0.cpp
rm -f c*.txt