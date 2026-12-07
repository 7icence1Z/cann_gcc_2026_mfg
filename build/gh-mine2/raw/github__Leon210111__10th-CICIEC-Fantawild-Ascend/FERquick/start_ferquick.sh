#!/usr/bin/env bash
# FERquick startup script with correct CANN 8.0 environment

# Load system CANN 8.0 environment
source /usr/local/Ascend/ascend-toolkit/set_env.sh

# Navigate to project directory
cd /home/HwHiAiUser/nvme/ai_development/FERquick

# Start FERquick service
python main.py --enable-ws --enable-webrtc --enable-init-http  --frame-skip 5 "$@"
