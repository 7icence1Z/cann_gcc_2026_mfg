"""Exercise nonzero offsets, pitched coordinates and transposed storage via the public ACL entry."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path('2_roxy/qianyucloud').resolve()))
import np as cloud

rc,src,err=cloud.run('cat /root/rb/bin/driver25.cpp',30)
assert rc==0
at=src.index('    int rc = (int)aclInit')
src=src[:at]+'''    int pointLayout=argc>11 ? atoi(argv[11]) : 0;
    int off=pointLayout==1 ? 8 : 0;
    int pitch=pointLayout==2 ? D+1 : D;
    bool trans=pointLayout==3;
    size_t elem=h16?2:4;
    auto pack=[&](std::vector<char>& v,long rows) {
        auto orig=v; v.assign(elem*(off+rows*pitch),0);
        for(long i=0;i<rows;++i) for(long d=0;d<D;++d) {
            long idx=off+(trans ? d*rows+i : i*pitch+d);
            memcpy(v.data()+elem*idx, orig.data()+elem*(i*D+d), elem);
        }
    };
    pack(bx,n); pack(by,m);
    printf("point_layout=%d offset=%d pitch=%d trans=%d\\n",pointLayout,off,pitch,(int)trans);
'''+src[at:]
for key,rows in [('x','n'),('y','m')]:
    line=f'{key}s[2] = {{D, 1}};'
    assert src.count(line)==1
    src=src.replace(line,f'{key}s[2] = {{trans?1:pitch, trans?{rows}:1}}, {key}store[1] = {{off+{rows}*pitch}};')
    old=f'adt, {key}s, 0, ACL_FORMAT_ND, {key}d, 2, d{key}'
    assert src.count(old)==1
    src=src.replace(old,f'adt, {key}s, off, ACL_FORMAT_ND, pointLayout?{key}store:{key}d, pointLayout?1:2, d{key}')
script=r"""set -e
export LD_LIBRARY_PATH=/usr/local/Ascend/driver/lib64:/usr/local/Ascend/driver/lib64/common:/usr/local/Ascend/driver/lib64/driver
source /usr/local/Ascend/ascend-toolkit/set_env.sh >/dev/null 2>&1
cd /root/rb/bin
cat >driver26.cpp <<'CPP'
SOURCE
CPP
AH=/usr/local/Ascend/cann-9.0.0/aarch64-linux
A=/root/rb/inst/v754-densitycells/install/vendors/customize/op_api
g++ -std=c++17 -O2 driver26.cpp -o driver26 -I$AH/include -I$A/include -L$A/lib -L$AH/lib64 -lcust_opapi -lnnopbase -lascendcl -ldl
save=$LD_LIBRARY_PATH
exec 9>/root/rb/ab24-device.lock
flock 9
for layout in 0 1 2 3; do
 for ver in v735-qcells-ncby-n v754-densitycells v759-pairstridefix; do
    I=/root/rb/inst/$ver/install/vendors/customize
    export ASCEND_CUSTOM_OPP_PATH=$I LD_LIBRARY_PATH=$I/op_api/lib:$save
    echo "$layout $ver"
    rc=0
    timeout 25 ./driver26 20 8 448 2 1 3 /root/rb/bins/contract24_overlap fp32 0 0 "$layout" || rc=$?
    echo process_rc=$rc
 done
done""".replace('SOURCE',src)
rc,out,err=cloud.run('bash -s',360,stdin_text=script)
(Path(__file__).parent/'point_views.log').write_text(out+'\n'+err+f'\nRC={rc}\n',encoding='utf-8')
print(rc,out[-500:],err[-500:])
sys.exit(rc)
