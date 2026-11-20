#!/bin/bash
# h73 — v376-tailfill DOES NOT COMPILE as written.  This builds a minimal 3-arg patch
#       in a separate variant root to (a) confirm the signature and (b) let us RE-test the idea.
#   patch = drop the 4th argument (DataCopyPadExtParams) on the UB->GM direction only.
set +e
OLD=/workspace/dsh/variants/v376-tailfill
S=/workspace/dsh/variants/v376tf3
rm -rf $S
mkdir -p $S
cp -r $OLD/src $S/src
echo "=== before ==="
grep -n 'DataCopyPad(g, src, ep' $S/src/op_kernel/radius.cpp
sed -i 's|DataCopyPad(g, src, ep, pp);|DataCopyPad(g, src, ep);|' $S/src/op_kernel/radius.cpp
echo "=== after ==="
grep -n 'DataCopyPad(g, src, ep' $S/src/op_kernel/radius.cpp
diff <(cat $OLD/src/op_kernel/radius.cpp) <(cat $S/src/op_kernel/radius.cpp) | head -20
tar czf $S/pkg.tar.gz -C $S/src .
echo "pkg: $(stat -c %s $S/pkg.tar.gz) B"
echo
VAR_ROOT=$S bash /workspace/dsh/scripts/h61_build_real.sh
