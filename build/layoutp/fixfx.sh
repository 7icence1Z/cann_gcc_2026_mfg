set +e
L=/workspace/dsh/lay
for CELL in c7n1024 c7n1880; do
  mkdir -p $L/fx_$CELL
  for f in x.bin y.bin ptrx.bin ptry.bin ref.bin meta.txt; do
    g=$L/up/fx_${CELL}_$f.gz
    cat $g.p* > $g
    gunzip -f $g
    mv ${g%.gz} $L/fx_$CELL/$f
  done
  ls -l $L/fx_$CELL
  md5sum $L/fx_$CELL/*
  cat $L/fx_$CELL/meta.txt
done
