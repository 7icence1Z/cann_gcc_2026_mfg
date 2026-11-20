V=/workspace/dsh/variants/v378-p6tail
L=$V/logs/build.log
echo "=== build.log size: $(stat -c%s $L 2>/dev/null) B ==="
echo
echo '--- 1. every line that invokes a compiler/driver ---'
grep -nE 'ccec|bisheng|cce-clang|op_compiler|ascendc' $L | cut -c1-400 | head -20
echo
echo '--- 2. the kernel-side define set (-D ...) ---'
grep -oE '\-D[A-Za-z_][A-Za-z0-9_]*(=[^ ]*)?' $L | sort -u | head -40
echo
echo '--- 3. the -mllvm / --cce- flags actually used ---'
grep -oE '(\-\-cce[-a-z0-9=]*|\-mllvm [^ ]+)' $L | sort -u | head -40
echo
echo '--- 4. arch / std / -O ---'
grep -oE '(\-\-cce-aicore-arch=[a-z0-9-]+|std=c\+\+[0-9]+|\-O[0-3s])' $L | sort -u
echo
echo '--- 5. devkit version header ---'
grep -oE '\-include [^ ]+' $L | sort -u | head
grep -rhE 'ASC_DEVKIT_VERSION_NUM|ASCEND_DEVKIT' /usr/local/Ascend/cann-9.2.1/aarch64-linux/ascend_devkit_version.h 2>/dev/null | head -5
echo
echo '--- 6. compiler identity ---'
which bisheng ccec 2>/dev/null
bisheng --version 2>&1 | head -3
echo
echo '--- 7. the .o files and their link step ---'
ls -l $V/build_out/*.o 2>/dev/null | head
grep -nE '\bld\b|ld\.lld|link' $L | cut -c1-300 | head -5
