set +e
R=/workspace/dsh/wr/tabslim
echo "=== arms ==="
ls -d $R/p*/ 2>/dev/null
for a in p574 p593 p593d p593e; do
  [ -f $R/$a/kernel_md5.txt ] && echo "$a kernel_md5=$(cat $R/$a/kernel_md5.txt)"
  [ -d $R/$a/install/vendors/custom/op_api/lib ] && echo "$a op_api ok"
done
echo "=== fx ==="
ls -d $R/fx/*/ 2>/dev/null | tr '\n' ' '; echo
echo "=== driver ==="
ls -l $R/driver3* /workspace/dsh/wr/ab/driver3 2>/dev/null
echo "=== out dir ==="
ls -d $R/out 2>/dev/null
