#!/bin/bash
# 23 — Stage 2c: (a) install the op package to a PRIVATE dir, (b) enumerate the
# python `acl` module surface (tensor + event + stream) so the driver can be pure python.
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
P=/workspace/dsh/builds/harness-addcustom/proj
INS=/workspace/dsh/builds/harness-addcustom/install
rm -rf $INS && mkdir -p $INS

echo "===== 1. install run package to private dir ====="
bash $P/build_out/custom_opp_openEuler_aarch64.run --quiet --nox11 --install-path=$INS 2>&1 | tail -12
echo "install rc=$?"
echo "--- tree (depth 4) ---"
find $INS -maxdepth 4 -type d | sort

echo
echo "===== 2. python acl module surface ====="
python3 - <<'PY'
import acl
names = [n for n in dir(acl) if not n.startswith('_')]
print("acl toplevel:", names)
for sub in ("rt", "op", "mdl", "util", "sys", "prof"):
    m = getattr(acl, sub, None)
    if m is None:
        print(f"  acl.{sub}: MISSING"); continue
    ns = [n for n in dir(m) if not n.startswith('_')]
    print(f"  acl.{sub}({len(ns)}):", ",".join(ns))
PY

echo
echo "===== 3. tensor/event/stream helpers ====="
python3 - <<'PY'
import acl, inspect
for fn in ("create_tensor","destroy_tensor","get_tensor_desc","rt.malloc","rt.memcpy",
           "rt.create_stream","rt.create_event","rt.record_event","rt.synchronize_event",
           "rt.get_event_elapsed_time","op.create_tensor","util.numpy_to_ptr"):
    obj = acl
    ok = True
    for part in fn.split('.'):
        obj = getattr(obj, part, None)
        if obj is None: ok = False; break
    print(f"  {fn:32s} {'OK' if ok else 'MISSING'}")
PY
