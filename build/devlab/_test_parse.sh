#!/bin/bash
# _test_parse.sh -- unit test for entry_arms.sh's log parser (run on Windows w/ git bash or on the 910B)
# Usage: bash build/devlab/_test_parse.sh
set +e
pick_py () {
  local c
  for c in python3 python; do
    if command -v "$c" >/dev/null 2>&1 && "$c" -c "import sys" >/dev/null 2>&1; then
      echo "$c"; return 0
    fi
  done
  return 1
}
PYBIN=${PYBIN:-$(pick_py)}
[ -n "$PYBIN" ] || { echo "ABORT: no working python3/python"; exit 9; }
TMPLOG=/tmp/_parse_unit.log
cat > $TMPLOG <<'EOF'
g++ rc=0 bin=123456 B
===== run =====
  MIS ref==-1:3 ref==hit:0
  R0 i0: 1 2 3
SHAPE n=2048    m=120    k=20  hits~3   ws=0  med=    9.163 us  min=    9.101  cyc/pair=0.1234  cyc/q=     123  mis=3
SHAPE n=2048    m=120    k=20  hits~3   ws=0  med=    8.977 us  min=    8.900  cyc/pair=0.1234  cyc/q=     123  mis=3
----- driver rc=0 -----
SHAPE n=2048    m=120    k=20  hits~3   ws=0  med=    9.402 us  min=    9.300  cyc/pair=0.1234  cyc/q=     123  mis=3
EOF
meds=$(grep -oE 'med=[[:space:]]*[0-9]+\.[0-9]+' $TMPLOG | grep -oE '[0-9]+\.[0-9]+')
med=$(printf '%s\n' "$meds" | $PYBIN -c "
import sys
v=[float(x) for x in sys.stdin.read().split()]
v.sort()
if not v: print('NA'); raise SystemExit
n=len(v); print('%.3f' % (v[n//2] if n%2 else 0.5*(v[n//2-1]+v[n//2])))
")
mins=$(grep -oE 'min=[[:space:]]*[0-9]+\.[0-9]+' $TMPLOG | grep -oE '[0-9]+\.[0-9]+')
mis=$(grep -oE 'mis=[0-9]+' $TMPLOG | tail -1)
echo "meds : $meds"
echo "mins : $mins"
echo "med  : $med   (expect 9.163)"
echo "mis  : $mis   (expect mis=3)"
got=$(printf '%s\n' "$meds" | tr '\n' ' ' | sed 's/ *$//')
if [ "$med" = "9.163" ] && [ "$got" = "9.163 8.977 9.402" ]; then
  echo "RESULT: PARSE OK"
else
  echo "RESULT: PARSE FAIL"
fi
rm -f $TMPLOG
