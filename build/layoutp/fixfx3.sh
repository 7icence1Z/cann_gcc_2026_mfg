set +e
L=/workspace/dsh/lay
for c in c4sh c5sh; do
  mkdir -p $L/fx_$c
  for f in x.bin y.bin ptrx.bin ptry.bin ref.bin meta.txt; do
    g=$L/up/fx_${c}_$f.gz
    cat $g.p* > $g
    gunzip -f $g
    mv ${g%.gz} $L/fx_$c/$f
  done
  echo "$c: $(cat $L/fx_$c/meta.txt) $(stat -c %s $L/fx_$c/ref.bin) B ref"
done
ls -l $L/fx_c4sh $L/fx_c5sh
echo FXDONE2
