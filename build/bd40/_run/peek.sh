set +e
D=/workspace/dsh/wr/ab/cl_bg
echo "=== out.txt 行数 / 是否收尾 ==="
wc -l $D/out.txt 2>/dev/null
grep -c '^ARM' $D/out.txt 2>/dev/null
grep -c 'CLIFF-END' $D/out.txt 2>/dev/null
echo "=== 逐臂 ==="
grep -E '^(CLIFF|META|ARM|BDENV)' $D/out.txt 2>/dev/null
echo "=== 现存 arm 日志数 ==="
ls /workspace/dsh/wr/ab/cl_c4like_bdenv/*.log 2>/dev/null | wc -l
ps -ef | grep -c '[d]river3'
