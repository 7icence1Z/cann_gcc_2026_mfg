"""Build artifacts are installed privately. Each result uses the full public ACL operator."""
from pathlib import Path
import hashlib
import re
import sys
sys.path.insert(0,str(Path('2_roxy/qianyucloud').resolve()))
import np as cloud

root=Path(__file__).parent
ver=sys.argv[1]
assert re.fullmatch(r'v[0-9]+-[a-z0-9-]+',ver)
script="""set -eo pipefail
V=/root/rb/inst/VARIANT
grep -qx BUILD_RC=0 "$V/logs/build.log"
cd "$V/src"
md5sum -c - <<'HASHES'
FILES
HASHES
export LD_LIBRARY_PATH=/usr/local/Ascend/driver/lib64:/usr/local/Ascend/driver/lib64/common:/usr/local/Ascend/driver/lib64/driver
source /usr/local/Ascend/ascend-toolkit/set_env.sh >/dev/null 2>&1
exec 9>/root/rb/ab24-device.lock
flock 9
if ! test -f "$V/install/vendors/customize/op_api/lib/libcust_opapi.so"; then
    run=$(find "$V/proj/build_out" -maxdepth 1 -name '*.run' -print -quit)
    bash "$run" --quiet --nox11 --install-path="$V/install" >"$V/logs/install_contract.log" 2>&1
fi
flock -u 9
cat >"$V/contract.py" <<'ORACLE'
SUITE
ORACLE
python3 "$V/contract.py" --small VARIANT
python3 "$V/contract.py" VARIANT
I=$V/install/vendors/customize
export ASCEND_CUSTOM_OPP_PATH=$I LD_LIBRARY_PATH=$I/op_api/lib:$LD_LIBRARY_PATH
flock 9
for off in 0 3 7; do
    for pair in 'overlap 20 8 448 2 1 fp32 0' 'firstk_tiles 19 5 8197 2 .125 fp16 1'; do
        read tag m k n d r dt ign <<< "$pair"
        timeout 35 /root/rb/bin/driver27 "$m" "$k" "$n" "$d" "$r" 3 "/root/rb/bins/contract24_$tag" "$dt" "$ign" 0 "$off"
    done
done
"""
files=['op_kernel/radius.cpp','op_kernel/radius_tiling.h','op_kernel/tiling_key_radius.h','op_host/radius.cpp']
hashes='\n'.join(f'{hashlib.md5((root/ver/f).read_bytes()).hexdigest()}  {f}' for f in files)
script=script.replace('FILES',hashes).replace('VARIANT',ver).replace('SUITE',(root/'contract_cases.py').read_text('utf8'))
rc,out,err=cloud.run('bash -s',1800,stdin_text=script)
(root/(ver+'-device.log')).write_text(out+'\n'+err+f'\nRC={rc}\n',encoding='utf8')
print(rc,out[-500:],err[-350:])
sys.exit(rc)
