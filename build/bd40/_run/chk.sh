set +e
echo "=== bdenv 构建日志关键行 ==="
grep -nE '^(=== |configure rc|build rc|install rc|RUN=|kernel md5|578a)' /workspace/dsh/wr/ab/logs_ub/bdenv.log | head -20
echo "=== 内核 .o 体积 ==="
find /workspace/dsh/wr/ab_ubdeep/proj_ub/build -name '*_mix_aiv_0.o' -o -name '*.o' 2>/dev/null | grep -i radi | head -5
find /workspace/dsh/wr/ab_ubdeep/proj_ub/build -name '*.o' 2>/dev/null | head -8 | xargs -r ls -l 2>/dev/null
echo "=== 安装树 ==="
ls /workspace/dsh/wr/ab/pinstall/bdenv/vendors/custom/op_api/lib 2>/dev/null
cat /workspace/dsh/wr/ab/pinstall/bdenv/kernel_md5.txt 2>/dev/null
echo "=== 夹具 ==="
ls -d /workspace/dsh/wr/ab/fx_c4like /workspace/dsh/wr/ab/fx_c5like /workspace/dsh/wr/ab/fx_c4ms /workspace/dsh/wr/ab/fx_c3o950 2>/dev/null
for f in fx_c4like fx_c5like fx_c4ms; do echo -n "$f: "; cat /workspace/dsh/wr/ab/$f/meta.txt 2>/dev/null; echo; done
echo "=== driver3 ==="
ls -l /workspace/dsh/wr/ab/driver3 2>/dev/null
