set +e
L=/workspace/dsh/lay
for c in c4ms c5ms; do
  mkdir -p $L/fx_$c
  for f in x.bin y.bin ptrx.bin ptry.bin ref.bin meta.txt; do
    g=$L/up/fx_${c}_$f.gz
    cat $g.p* > $g
    gunzip -f $g
    mv ${g%.gz} $L/fx_$c/$f
  done
  echo "$c $(cat $L/fx_$c/meta.txt) $(stat -c %s $L/fx_$c/ref.bin) refB"
done
bash /workspace/dsh/scripts/lay_ab.sh long2 3 20 v511-f2cast v565-lay-novg
echo M3DONE
