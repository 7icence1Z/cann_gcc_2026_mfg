#!/bin/bash
# stage + build v441-mixprobe (probe package).  Src of truth on the container:
#   /workspace/dsh/variants/v441-mixprobe/{pkg.tar.gz ~ v431, radius_probe.h, _stage441.sh}
# The probe is spliced in by exact literal replacement (diff is 4 one-liners + 1 include).
set +e
V=/workspace/dsh/variants/v441-mixprobe
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null

echo "===== 1. unpack v431 source ====="
rm -rf $V/src $V/proj $V/logs
mkdir -p $V/src $V/logs
tar xzf $V/pkg.tar.gz -C $V/src
echo "tar rc=$?"
find $V/src -type f | sort

echo
echo "===== 2. splice probe ====="
cp -f $V/radius_probe.h $V/src/op_kernel/radius_probe.h
python3 - "$V/src" <<'PY'
import sys, io, os
root = sys.argv[1]
k = os.path.join(root, 'op_kernel', 'radius.cpp')
h = os.path.join(root, 'op_host', 'radius.cpp')

s = io.open(k, encoding='utf-8', errors='surrogateescape').read()
n0 = len(s)
reps = [
 ('#include "kernel_operator.h"',
  '#include "kernel_operator.h"\n#include "radius_probe.h"    // [v441] cube probe', 1),
 ('KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);',
  'KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIC_1_2);   // [v441] probe: wake the AI Core', 1),
 ('    (void)workspace;',
  '    if (!ASCEND_IS_AIV) { radprobe::AicBody(workspace); return; }   // [v441] AIC arm', 1),
 ('    op.Process();',
  '    op.Process();\n    radprobe::AivGate(workspace, out);   // [v441] AIV arm', 1),
]
for old, new, want in reps:
    got = s.count(old)
    if got != want:
        print('FAIL: %r occurs %d times (want %d)' % (old, got, want)); sys.exit(3)
    s = s.replace(old, new)
io.open(k, 'w', encoding='utf-8', errors='surrogateescape').write(s)
print('kernel spliced: %d -> %d bytes' % (n0, len(s)))

t = io.open(h, encoding='utf-8', errors='surrogateescape').read()
old = 'currentWorkspace[0] = 0;'
if t.count(old) != 1:
    print('FAIL: workspace line occurs %d times' % t.count(old)); sys.exit(4)
t = t.replace(old, 'currentWorkspace[0] = 45056;   // [v441] probe scratch')
io.open(h, 'w', encoding='utf-8', errors='surrogateescape').write(t)
print('host patched')
PY
echo "splice rc=$?"

echo
echo "===== 3. msopgen gen ====="
cat > $V/radius.json <<'EOF'
[
{
  "op": "Radius",
  "input_desc": [
    {"name": "x",     "param_type": "required", "format": ["ND"], "type": ["float"]},
    {"name": "y",     "param_type": "required", "format": ["ND"], "type": ["float"]},
    {"name": "ptr_x", "param_type": "required", "format": ["ND"], "type": ["int64"]},
    {"name": "ptr_y", "param_type": "required", "format": ["ND"], "type": ["int64"]}
  ],
  "output_desc": [
    {"name": "out",   "param_type": "required", "format": ["ND"], "type": ["int64"]}
  ]
}
]
EOF
msopgen gen -i $V/radius.json -c ai_core-ascend910b3 -f aclnn -lan cpp -out $V/proj -op Radius > $V/logs/gen.log 2>&1
echo "gen rc=$?"
tail -3 $V/logs/gen.log

echo
echo "===== 4. install sources ====="
cp -f $V/src/op_kernel/radius.cpp          $V/proj/op_kernel/radius.cpp
cp -f $V/src/op_kernel/radius_tiling.h     $V/proj/op_kernel/radius_tiling.h
cp -f $V/src/op_kernel/tiling_key_radius.h $V/proj/op_kernel/tiling_key_radius.h
cp -f $V/src/op_kernel/radius_probe.h      $V/proj/op_kernel/radius_probe.h
cp -f $V/src/op_host/radius.cpp            $V/proj/op_host/radius.cpp
for f in op_kernel/radius.cpp op_kernel/radius_probe.h op_host/radius.cpp; do
  echo "  $f  $(stat -c %s $V/proj/$f) B  $(md5sum $V/proj/$f | cut -c1-32)"
done

echo
echo "===== 5. launch build.sh detached ====="
rm -f $V/logs/build.log $V/logs/build.done
cat > $V/launch_build.sh <<'EOS'
#!/bin/bash
V=/workspace/dsh/variants/v441-mixprobe
cd $V/proj || exit 2
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
bash build.sh > $V/logs/build.log 2>&1
echo "BUILD_RC=$?" >> $V/logs/build.log
find $V/proj -name 'custom_opp_*.run' >> $V/logs/build.log 2>&1
touch $V/logs/build.done
EOS
chmod +x $V/launch_build.sh
setsid nohup bash $V/launch_build.sh > $V/logs/nohup.log 2>&1 < /dev/null &
sleep 3
echo "launched"
ls -l $V/logs/
