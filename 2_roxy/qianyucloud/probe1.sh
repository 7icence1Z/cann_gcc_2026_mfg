export LD_LIBRARY_PATH=/usr/local/Ascend/driver/lib64:/usr/local/Ascend/driver/lib64/common:/usr/local/Ascend/driver/lib64/driver:/usr/local/Ascend/cann-9.0.0/aarch64-linux/lib64:$LD_LIBRARY_PATH
echo "== toolkit bin =="
ls /usr/local/Ascend/cann-9.0.0/aarch64-linux/bin/ | head -24
echo "== msopgen/ascendc =="
find /usr/local/Ascend/cann-9.0.0 -maxdepth 3 -name 'msopgen*' 2>/dev/null | head -3
ls -d /usr/local/Ascend/cann-9.0.0/*/compiler/tikcpp 2>/dev/null | head -2
echo "== gcc/python =="
which gcc g++ cmake python3 2>/dev/null
gcc --version 2>/dev/null | head -1
python3 -c 'import numpy,sys;print("numpy",numpy.__version__,"py",sys.version.split()[0])'
echo "== platform ini =="
ls /usr/local/Ascend/cann-9.0.0/aarch64-linux/data/platform_config/ 2>/dev/null | head -8
echo "== disk =="
df -h / /model 2>/dev/null | head -6
echo "== soc version =="
cat /usr/local/Ascend/cann-9.0.0/aarch64-linux/data/platform_config/Ascend910B2.ini 2>/dev/null | head -12
