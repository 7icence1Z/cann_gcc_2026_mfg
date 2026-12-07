set +e
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
echo "=== nm libplatform.so (devlib) ==="
nm -D --defined-only $AH/devlib/libplatform.so 2>/dev/null | grep -iE 'GetCoreNum|PlatformAscendCManager' | head -20
echo "=== nm -C ==="
nm -DC --defined-only $AH/devlib/libplatform.so 2>/dev/null | grep -iE 'GetCoreNumAiv|PlatformAscendCManager::platformInfo' | head
echo
echo "=== 找带这些符号的库 ==="
for f in $(find $AH -name '*.so' -o -name '*.a' 2>/dev/null | head -400); do
  if nm -DC --defined-only $f 2>/dev/null | grep -q 'PlatformAscendCManager::platformInfo'; then echo "HIT $f"; fi
done
echo
echo "=== build log tail ==="
tail -6 /workspace/dsh/wr/ab/logs_ub/bdenv.log 2>/dev/null
