#!/bin/bash
set +e
mkdir -p /workspace/dsh/c6
cat > /workspace/dsh/c6/manifest.txt <<'MEOF'
CMakeLists.txt 390 4b962bf68579a72538511404c5ee7ebf
op_host/CMakeLists.txt 575 156a767197b79d52b68aaaed30bce2d7
op_host/radius.cpp 8842 8c80f94c845fdd5418c2f08b4bf946e2
op_kernel/CMakeLists.txt 293 a24f638f4d4a7bcc75a0c6b287d9dc67
op_kernel/radius.cpp 110888 485f36c87008d2e96a4dffb7407b27b3
op_kernel/radius_tiling.h 1562 1036a15004028cf2b3069319c56a7618
op_kernel/tiling_key_radius.h 322 617ecda0a215f355f7493123eb2fefc3
MEOF
cat /workspace/dsh/c6/manifest.txt
