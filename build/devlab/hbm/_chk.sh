#!/bin/bash
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh
VER=/usr/local/Ascend/cann-9.2.1/aarch64-linux
INC=""
for d in $(find $VER/asc $VER/include -maxdepth 4 -type d); do INC="$INC -I$d"; done
D=/tmp/dsh/hbmchk
mkdir -p $D
cp -f /workspace/dsh/builds/hbm/files/hbm_k.cpp $D/
cp -f /workspace/dsh/builds/hbm/files/hbm_tiling.h $D/
echo "=== kernel compile check (dav-c220-vec) ==="
bisheng -xcce --cce-aicore-arch=dav-c220-vec --cce-aicore-only -std=c++17 -O2 -Wno-c++17-extensions $INC -DASCENDC_CPU_DEBUG=0 -c $D/hbm_k.cpp -o $D/hbm_k.o > $D/k.log
echo "rc=$?"
sz=$(stat -c %s $D/hbm_k.o 2> $D/e.log || echo 0)
echo "obj=$sz"
grep -E "error" $D/k.log | head -20
echo "=== host compile check ==="
g++ -std=c++17 -fsyntax-only -I$VER/include -I$VER/asc/include $D/../../dsh/hbmchk/../dsh/builds/hbm/files /workspace/dsh/builds/hbm/files/hbm.host.cpp > $D/h.log
echo "host rc=$?"
head -20 $D/h.log
