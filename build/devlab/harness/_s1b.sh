V=/workspace/dsh/variants/v378-p6tail
B=$V/proj/build_out
echo '=== 1. find flags.make / build.make / compile_commands ==='
find $B -name 'flags.make' -o -name 'build.make' -o -name 'compile_commands.json' -o -name 'CMakeCache.txt' 2>/dev/null | head -20
echo
echo '=== 2. the kernel target flags.make (this is the authoritative cmdline) ==='
F=$(find $B -path '*ascendc*' -name 'flags.make' 2>/dev/null | head -1)
echo "FILE=$F"
[ -n "$F" ] && cat $F | head -40
echo
echo '=== 3. any build.make with the ccec/bisheng rule ==='
for g in $(find $B -name 'build.make' 2>/dev/null | head -8); do
  if grep -qE 'bisheng|ccec' $g 2>/dev/null; then
    echo "--- $g ---"
    grep -E 'bisheng|ccec' $g | cut -c1-600 | head -4
  fi
done
echo
echo '=== 4. CMakeCache: kernel compiler + arch ==='
C=$(find $B -name 'CMakeCache.txt' | head -1)
echo "FILE=$C"
[ -n "$C" ] && grep -iE 'kernel|ascendc|cce|arch|compile' $C | head -25
