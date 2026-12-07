#!/bin/bash
# Build and run harness tools
# Usage: ./build.sh [build|run_baseline]

SHERPA_LIB=../demo/sherpa-onnx-lib
BUILD_DIR=$SHERPA_LIB/build
CANN_LIB=/usr/local/Ascend/ascend-toolkit/latest/lib64

export LD_LIBRARY_PATH=$BUILD_DIR/lib:$BUILD_DIR/_deps/onnxruntime-src/lib:$CANN_LIB

case "$1" in
  build)
    gcc streaming_baseline.c \
      -I$SHERPA_LIB \
      -L$BUILD_DIR/lib \
      -L$BUILD_DIR/_deps/onnxruntime-src/lib \
      -lsherpa-onnx-c-api -lonnxruntime \
      -o streaming_baseline
    echo "Build done: ./streaming_baseline"
    ;;
  run_baseline)
    ./streaming_baseline
    ;;
  *)
    echo "Usage: $0 [build|run_baseline]"
    ;;
esac
