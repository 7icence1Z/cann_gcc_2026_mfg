#!/bin/bash
# 08 —— 能不能在这台机器上真的跑算子（本地计时是最终目标）
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null

echo "===== 1. python 侧算子框架 ====="
for m in torch torch_npu numpy acl; do
  python3 - "$m" <<'EOF'
import importlib, sys
m = sys.argv[1]
try:
    mod = importlib.import_module(m)
    print("  %-9s %s" % (m, getattr(mod, "__version__", "present")))
except Exception as e:
    print("  %-9s MISSING (%s)" % (m, type(e).__name__))
EOF
done

echo
echo "===== 2. CANN python 包 ====="
ls /usr/local/Ascend/cann-9.2.1/python/site-packages 2>/dev/null | head -20

echo
echo "===== 3. msopgen ====="
msopgen --help 2>&1 | head -18

echo
echo "===== 4. 设备可见性 ====="
ls /dev/davinci* /dev/devmm_svm 2>/dev/null | head
python3 - <<'EOF'
import os
try:
    import acl
    print("  acl init:", acl.init())
    n = acl.rt.get_device_count()
    print("  device_count =", n)
    for i in range(min(n, 8)):
        print("   dev%d name = %s" % (i, acl.rt.get_device_name(i)))
except Exception as e:
    print("  acl probe failed:", type(e).__name__, e)
EOF

echo
echo "===== 5. 有没有现成的 ascendc 算子样例可抄 ====="
find / -maxdepth 6 -type d -name 'ascendc*' 2>/dev/null | grep -v cann-9.2.1 | head
find /usr/local/Ascend -maxdepth 5 -name 'msopgen*' -o -maxdepth 5 -name '*custom*op*' 2>/dev/null | head
echo "--- shared_assets ---"
ls /workspace/shared_assets 2>/dev/null | head
