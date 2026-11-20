B=/workspace/dsh/variants/v378-p6tail/proj/build_out
echo '=== 1. Radius_ascend910b build.make ==='
grep -nE 'bisheng|ccec|ascendc_compile|opc|\.o' $B/op_kernel/CMakeFiles/Radius_ascend910b.dir/build.make 2>/dev/null | cut -c1-500 | head -12
echo
echo '=== 2. whole tree: who mentions bisheng / --cce-aicore ==='
grep -rlE 'bisheng|--cce-aicore' $B 2>/dev/null | head -12
echo
echo '=== 3. kernel compile driver script ==='
ls $B/op_kernel/ 2>/dev/null | head -20
find $B/op_kernel -maxdepth 2 -name '*.json' -o -maxdepth 2 -name '*.sh' -o -maxdepth 2 -name '*.py' 2>/dev/null | head -20
echo
echo '=== 4. the tbe kernel json (holds compile options) ==='
find $B -name '*.json' -path '*ascend910b*' 2>/dev/null | head -10
for j in $(find $B -name '*.json' -path '*ascend910b*' 2>/dev/null | head -3); do echo "--- $j ($(stat -c%s $j) B) ---"; head -c 900 $j; echo; done
