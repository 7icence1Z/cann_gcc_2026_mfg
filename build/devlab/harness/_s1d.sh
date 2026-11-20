P=/usr/local/Ascend/cann-9.2.1/compiler/tikcpp/ascendc_kernel_cmake/fwk_modules/util/ascendc_compile_kernel.py
echo "=== $P ($(stat -c%s $P) B) ==="
echo '--- every literal flag / option string it builds ---'
grep -nE "cce-aicore|mllvm|bisheng|ccec|\-O3|std=c\+\+|arch=|dav-c|--cce" $P | cut -c1-260 | head -60
