"""Build an ACL driver with the statement's (2,M*K) output and optional padded/strided ptr views."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path('2_roxy/qianyucloud').resolve()))
import np as cloud
rc,src,err=cloud.run('cat /root/rb/bin/driver24.cpp',30)
assert rc==0 and src.count('int64_t od[1]')==1
i=src.index('    int rc = (int)aclInit')
src=src[:i]+'''    long viewX=bpx.size()/8,viewY=bpy.size()/8;
    int layout=argc>10 ? atoi(argv[10]) : 0;
    int pstride=layout==2 ? 2 : 1;
    auto pad=[&](std::vector<char>& buf,long size) {
        if (!layout) return;
        auto src=buf; buf.assign(8*(pstride*size+4),0);
        for(long i=0;i<size;++i) memcpy(buf.data()+8*i*pstride,src.data()+8*i,8);
    };
    pad(bpx,viewX); pad(bpy,viewY);
    printf("view ptr=%ld,%ld physical=%zu,%zu stride=%d out=[2,%ld]\\n",viewX,viewY,bpx.size()/8,bpy.size()/8,pstride,m*K);
'''+src[i:]
i=src.index('    int64_t pd[1]');j=src.index('    aclTensor',i)
src=src[:i]+'''    int64_t pd[1]={viewX},pyd[1]={viewY},ps[1]={pstride};
    int64_t sx[1]={(int64_t)bpx.size()/8},sy[1]={(int64_t)bpy.size()/8};
    int64_t od[2]={2,m*K},os[2]={m*K,1};
'''+src[j:]
src=src.replace('ACL_FORMAT_ND, pd, 1, dpx','ACL_FORMAT_ND, sx, 1, dpx').replace('ACL_FORMAT_ND, pyd, 1, dpy','ACL_FORMAT_ND, sy, 1, dpy')
src=src.replace('aclCreateTensor(od, 1, ACL_INT64, os, 0, ACL_FORMAT_ND, od, 1, dout)','aclCreateTensor(od, 2, ACL_INT64, os, 0, ACL_FORMAT_ND, od, 2, dout)')
assert 'ACL_FORMAT_ND, od, 2, dout' in src and 'ACL_FORMAT_ND, sy, 1, dpy' in src
script=r"""set -e
export LD_LIBRARY_PATH=/usr/local/Ascend/driver/lib64:/usr/local/Ascend/driver/lib64/common:/usr/local/Ascend/driver/lib64/driver
source /usr/local/Ascend/ascend-toolkit/set_env.sh >/dev/null 2>&1
cd /root/rb/bin
cat >driver25.cpp <<'CPP'
SOURCE
CPP
AH=/usr/local/Ascend/cann-9.0.0/aarch64-linux
A=/root/rb/inst/v735-qcells-ncby-n/install/vendors/customize/op_api
g++ -O2 -std=c++17 driver25.cpp -o driver25 -I$AH/include -I$A/include -L$A/lib -L$AH/lib64 -lcust_opapi -lnnopbase -lascendcl -ldl
save=$LD_LIBRARY_PATH
exec 9>/root/rb/ab24-device.lock
flock 9
for pair in 'overlap fp32 448 20 8 2 1 0' 'missing fp16 448 20 8 2 1 1' 'empty fp16 257 36 5 3 .5 1'; do
 read tag dt n m k d r ign <<<"$pair"
 for layout in 0 1 2; do
  for nver in v735-qcells-ncby-n v754-densitycells; do
   I=/root/rb/inst/$nver/install/vendors/customize
   export ASCEND_CUSTOM_OPP_PATH=$I LD_LIBRARY_PATH=$I/op_api/lib:$save
   echo "$tag $nver layout=$layout"
   rc=0
   timeout 30 ./driver25 $m $k $n $d $r 2 /root/rb/bins/contract24_$tag $dt $ign $layout || rc=$?
   echo process_rc=$rc
  done
 done
done
""".replace('SOURCE',src)
rc,out,err=cloud.run('bash -s',300,stdin_text=script)
(Path(__file__).parent/'views.log').write_text(out+'\n'+err+f'\nRC={rc}\n',encoding='utf8')
print(rc,out[-700:],err[-400:])
