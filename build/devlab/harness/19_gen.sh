#!/bin/bash
# 19 — Stage 2a: msopgen gen an aclnn custom-op project for AddCustom (2 in, 1 out)
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
MS=/usr/local/Ascend/cann-9.2.1/python/site-packages/msopgen
B=/workspace/dsh/builds/harness-addcustom
rm -rf $B && mkdir -p $B

echo "===== 0. valid compute-unit strings ====="
sed -n '360,412p' $MS/interface/arg_parser.py

echo
echo "===== 1. write IR json ====="
cat > $B/add_custom.json <<'EOF'
[
{
  "op": "AddCustom",
  "input_desc": [
    {"name": "x1", "param_type": "required", "format": ["ND"], "type": ["fp32"]},
    {"name": "x2", "param_type": "required", "format": ["ND"], "type": ["fp32"]}
  ],
  "output_desc": [
    {"name": "y", "param_type": "required", "format": ["ND"], "type": ["fp32"]}
  ]
}
]
EOF
cat $B/add_custom.json

echo
echo "===== 2. msopgen gen ====="
cd $B
msopgen gen -i $B/add_custom.json -c ai_core-ascend910b3 -f aclnn -lan cpp \
            -out $B/proj -op AddCustom 2>&1 | tail -25
echo "GEN_RC=$?"

echo
echo "===== 3. generated tree ====="
find $B/proj -type f | sort
