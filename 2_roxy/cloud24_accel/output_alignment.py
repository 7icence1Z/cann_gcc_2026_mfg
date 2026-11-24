from pathlib import Path
import sys
sys.path.insert(0,str(Path('2_roxy/qianyucloud').resolve()))
import np as cloud

rc,src,err=cloud.run('cat /root/rb/bin/driver25.cpp',30)
assert rc==0
def replace(old,new):
    global src
    assert src.count(old)==1,old
    src=src.replace(old,new)
replace('int rc = (int)aclInit','int offBytes=argc>11 ? 8*atoi(argv[11]) : 0;\n    if(offBytes<0 || offBytes>56) return 2;\n    int rc = (int)aclInit')
replace('aclrtMalloc(&dout, bref.size(),','aclrtMalloc(&dout, bref.size()+128,')
replace('int64_t xd[2]', '''if(rc==0) rc=aclrtMemset(dout,bref.size()+128,0x5a,bref.size()+128);
    void* result=(char*)dout+8+offBytes;
    printf("output_phase=%llu\\n",(unsigned long long)((uintptr_t)result%64));
    int64_t xd[2]''')
replace('od, 2, dout)','od, 2, result)')
replace('bref.size(), dout, bref.size(), ACL_MEMCPY_DEVICE_TO_HOST','bref.size(), result, bref.size(), ACL_MEMCPY_DEVICE_TO_HOST')
replace('    printf("RUN rc=', '''    if(call_rc==0) {
        std::vector<unsigned char> guard(bref.size()+128);
        int rr=aclrtMemcpy(guard.data(),guard.size(),dout,guard.size(),ACL_MEMCPY_DEVICE_TO_HOST);
        int corrupt=0;
        if(!rr) for(size_t j=0;j<guard.size();++j)
            if((j<(size_t)(8+offBytes) || j>=bref.size()+8+offBytes) && guard[j]!=0x5a) ++corrupt;
        printf("guard_rc=%d corrupt=%d\\n",rr,corrupt);
        if(rr || corrupt) call_rc=rr ? rr : -3;
    }
    printf("RUN rc=''')
script=r"""set -e
export LD_LIBRARY_PATH=/usr/local/Ascend/driver/lib64:/usr/local/Ascend/driver/lib64/common:/usr/local/Ascend/driver/lib64/driver
source /usr/local/Ascend/ascend-toolkit/set_env.sh >/dev/null 2>&1
cd /root/rb/bin
cat >driver27.cpp <<'CPP'
SOURCE
CPP
AH=/usr/local/Ascend/cann-9.0.0/aarch64-linux
A=/root/rb/inst/v754-densitycells/install/vendors/customize/op_api
g++ -std=c++17 -O2 driver27.cpp -o driver27 -I$AH/include -I$A/include -L$A/lib -L$AH/lib64 -lcust_opapi -lnnopbase -lascendcl -ldl
save=$LD_LIBRARY_PATH
exec 9>/root/rb/ab24-device.lock
flock 9
for case in 'overlap 20 8 448 2 1 fp32 0' 'empty 36 5 257 3 .5 fp16 1'; do
 read tag m k n d r dt ign <<< "$case"
 for ver in v754-densitycells v759-pairstridefix; do
    I=/root/rb/inst/$ver/install/vendors/customize
    export ASCEND_CUSTOM_OPP_PATH=$I LD_LIBRARY_PATH=$I/op_api/lib:$save
    for off in 0 1 2 3 4 5 6 7; do
        echo "$tag $ver offset=$off"
        rc=0
        timeout 25 ./driver27 "$m" "$k" "$n" "$d" "$r" 4 "/root/rb/bins/contract24_$tag" "$dt" "$ign" 0 "$off" || rc=$?
        echo process_rc=$rc
    done
 done
done""".replace('SOURCE',src)
rc,out,err=cloud.run('bash -s',900,stdin_text=script)
(Path(__file__).parent/'output_alignment.log').write_text(out+'\n'+err+f'\nRC={rc}\n',encoding='utf-8')
print(rc,out[-450:],err[-350:])
sys.exit(rc)
