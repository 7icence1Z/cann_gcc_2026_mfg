set +e
for f in /workspace/dsh/lay/ab_c3sh_v511-f2cast_vs_v566-lay-d2nig_3x20.log /workspace/dsh/lay/ab_c4ms_v511-f2cast_vs_v566-lay-d2nig_3x20.log; do
  echo "== $(basename $f)"; grep -hE 'r[123] |OUTMD5' $f 2>/dev/null
done
echo READ566
