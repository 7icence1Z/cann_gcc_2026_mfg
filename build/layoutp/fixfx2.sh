set +e
L=/workspace/dsh/lay
mkdir -p $L/fx_c1n1024
for f in x.bin y.bin ptrx.bin ptry.bin ref.bin meta.txt; do
  g=$L/up/fx_c1n1024_$f.gz
  cat $g.p* > $g
  gunzip -f $g
  mv ${g%.gz} $L/fx_c1n1024/$f
done
md5sum $L/fx_c1n1024/*
cat $L/fx_c1n1024/meta.txt
echo FXDONE
