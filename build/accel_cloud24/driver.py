from pathlib import Path
import sys
sys.path.insert(0,str(Path("2_roxy/qianyucloud").resolve()))
import np
src=Path("build/devlab/harness/h70_shared_driver.sh").read_text(encoding="utf8").split("cat > $S/driver2.cpp <<'EOF'\n")[1].split("\nEOF")[0]
src=src.replace("pd[1] = {2}","pd[1] = {(int64_t)bpx.size()/8}, pyd[1] = {(int64_t)bpy.size()/8}")
src=src.replace("tpy = aclCreateTensor(pd, 1, ACL_INT64, ps, 0, ACL_FORMAT_ND, pd, 1, dpy)",
                "tpy = aclCreateTensor(pyd, 1, ACL_INT64, ps, 0, ACL_FORMAT_ND, pyd, 1, dpy)")
assert "ACL_FORMAT_ND, pyd, 1, dpy" in src
src=src.replace("r, K, false, to", "r, K, argc>9 && atoi(argv[9])!=0, to")
rc,out,err=np.run("bash -s",120,stdin_text=f"""set -e
cd /root/rb/bin
export LD_LIBRARY_PATH=/usr/local/Ascend/driver/lib64:/usr/local/Ascend/driver/lib64/common:/usr/local/Ascend/driver/lib64/driver
source /usr/local/Ascend/ascend-toolkit/set_env.sh >/dev/null
cat >driver24.cpp <<'DRIVER'
{src}
DRIVER
AH=/usr/local/Ascend/cann-9.0.0/aarch64-linux
I=/root/rb/inst/v735-qcells-ncby-n/install/vendors/customize/op_api
g++ -O2 -std=c++17 driver24.cpp -o driver24 -I$AH/include -I$I/include -L$I/lib -L$AH/lib64 -lcust_opapi -lnnopbase -lascendcl -ldl
""")
print(rc,out,err)
sys.exit(rc)
