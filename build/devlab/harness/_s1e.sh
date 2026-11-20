D=/usr/local/Ascend/cann-9.2.1/compiler/tikcpp/ascendc_kernel_cmake
echo "=== grep the CANN cmake tree for the exact kernel flag set ==="
for f in 'cce-aicore-arch' 'cce-aicore-lang' 'cce-aicore-only' 'cce-auto-sync' 'cce-aicore-stack-size' \
         'cce-aicore-function-stack-size' 'cce-aicore-record-overflow' 'cce-aicore-addr-transform' \
         'cce-aicore-dcci-insert-for-scalar' 'TILING_KEY_VAR' 'asc_devkit_version.h' 'dav-c220'; do
  n=$(grep -rl "$f" $D 2>/dev/null | wc -l)
  printf '%-42s files=%s  ' "$f" "$n"
  grep -rl "$f" $D 2>/dev/null | head -2 | tr '\n' ' '
  echo
done
echo
echo '=== the file(s) that build the actual command line ==='
grep -rlE 'cce-aicore-arch|bisheng' $D 2>/dev/null | head -8
echo
echo '=== show the flag block, once found ==='
F=$(grep -rlE 'cce-aicore-stack-size' $D 2>/dev/null | head -1)
echo "FILE=$F"
[ -n "$F" ] && grep -nE 'cce-aicore|cce-auto-sync|mllvm|std=c\+\+|\-O3|include' "$F" | cut -c1-300 | head -40
