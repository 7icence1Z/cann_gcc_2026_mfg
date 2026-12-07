#!/bin/bash
# gengrid.sh —— 在**真机上**生成语义网格夹具（零二进制上传）
#   远端 python3.12 + numpy 2.5.4；gen_c3.py 用 RADIUS_REF 指到本目录那份 radius_ref.py
set +e
R=/workspace/dsh/wr/ab
G=$R/gen
export RADIUS_REF=$G/radius_ref.py
PY="python3 -B $G/gen_c3.py"

echo "== python: $(python3 -V 2>&1) / numpy: $(python3 -c 'import numpy;print(numpy.__version__)' 2>&1) =="

echo "## M 扫（m = 1..200，K=64 n=4096 r=0.12）"
for m in 1 2 3 7 8 15 16 17 31 32 33 39 40 41 47 48 49 63 64 65 79 80 81 95 96 97 127 128 129 160 191 192 193 199 200; do
  $PY $R/fx_c3gM$m $m 64 4096 2 1 1 fp16 0.12 | tail -1
done

echo "## N 扫（m=48 K=64，n = 256..16385）"
for n in 256 257 511 512 1023 1024 1025 2048 2049 4096 8192 16385; do
  $PY $R/fx_c3gN$n 48 64 $n 2 1 1 fp16 0.12 | tail -1
done

echo "## K 扫（m=64 n=4096，K = 1..128）"
for k in 1 2 3 4 5 7 8 16 31 32 33 63 64 65 128; do
  $PY $R/fx_c3gK$k 64 $k 4096 2 1 1 fp16 0.12 | tail -1
done

echo "== gengrid DONE: $(ls -d $R/fx_c3g* 2>/dev/null | wc -l) 档 =="
