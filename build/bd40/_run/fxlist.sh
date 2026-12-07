set +e
cd /workspace/dsh/wr/ab
for d in fx_*; do
  printf '%-24s :: %s\n' "$d" "$(cat $d/meta.txt 2>/dev/null)"
done
echo "---- devinfo ----"
ls /workspace/dsh/wr/ab_ubdeep/
ls /workspace/dsh/wr/ab/pinstall | tr '\n' ' '
echo
echo "---- lock ----"
ls -l /workspace/dsh/wr/build/.devlab_lock 2>/dev/null
cat /workspace/dsh/wr/build/.devlab_lock 2>/dev/null
