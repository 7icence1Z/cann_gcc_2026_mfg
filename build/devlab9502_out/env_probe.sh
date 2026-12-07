echo "=== host ==="; hostname; uname -a; nproc; free -g | head -2; df -h /workspace 2>&1 | tail -1
echo "=== npu-smi ==="; npu-smi info 2>&1 | head -40
echo "=== CANN dirs ==="; ls -l /usr/local/Ascend 2>&1
echo "=== version ==="; cat /usr/local/Ascend/ascend-toolkit/latest/compiler/version.info 2>&1 | head -10; cat /usr/local/Ascend/ascend-toolkit/latest/acl/version.info 2>&1 | head -5
echo "=== tools ==="; for t in msprof ascendc msopgen python3 g++ gcc bash; do printf "%-10s " $t; command -v $t || echo MISSING; done
echo "=== env ==="; env | grep -i -E "ascend|cann|npu|soc" | head -20
echo "=== /workspace ==="; ls -la /workspace | head -60
echo "=== /root ==="; ls -la /root 2>/dev/null | head -40
echo "=== sudo? ==="; id
echo "=== python ==="; python3 -c "import numpy,sys;print('py',sys.version.split()[0],'numpy',numpy.__version__)" 2>&1
echo "=== samples ==="; ls /usr/local/Ascend/ascend-toolkit/latest/samples 2>&1 | head -10
echo "=== soc ==="; ls /usr/local/Ascend/ascend-toolkit/latest/*/data/platform_config 2>/dev/null | head; ls /usr/local/Ascend/ascend-toolkit/latest/compiler/data/platform_config 2>/dev/null | head -20
