#!/bin/bash
# 00d —— 确认真机开着（这是"先验证再发"整条流程的前提）
set +e
echo "===== npu-smi ====="
npu-smi info 2>&1 | head -25

echo
echo "===== acl 设备数 + 一次最小 kernel 可用性 ====="
python3 - <<'PY'
import sys
try:
    import acl
except Exception as e:
    print("import acl FAILED:", e); sys.exit(0)
rc = acl.init()
print("acl.init rc =", rc)
rc, cnt = acl.rt.get_device_count()
print("get_device_count rc=%s count=%s" % (rc, cnt))
if cnt:
    rc = acl.rt.set_device(0)
    print("set_device rc =", rc)
    try:
        s, _ = acl.rt.create_stream()
        print("create_stream ok")
    except Exception as e:
        print("stream:", e)
PY

echo
echo "===== harness 子代理的跑测日志（最新 3 个）====="
for L in $(ls -t /workspace/dsh/logs/*.log 2>/dev/null | head -3); do
  echo "----- $L -----"
  tail -25 "$L"
  echo
done

echo
echo "===== 有没有装成功的自定义算子包 ====="
ls -la /workspace/dsh/builds/*/install/vendors/customize/op_api/lib 2>/dev/null | head -20
