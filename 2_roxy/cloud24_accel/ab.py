from pathlib import Path
import sys, time, re, os
from datetime import datetime
sys.path.insert(0,str(Path("2_roxy/qianyucloud").resolve()))
import np as cloud

base=os.getenv("RADIUS_AB_PARENT","v735-qcells-ncby-n")
assert re.fullmatch(r"v[0-9]+-[a-z0-9-]+",base)
name=sys.argv[1]
assert re.fullmatch(r"v[0-9]+-[a-z0-9-]+",name)
mode=sys.argv[2] if len(sys.argv)>2 else "main"
modes={
"main":[("c4","fp32",2,64,20000,6000),("c5","fp16",3,64,61440,5100)],
"all":[("c1","fp32",3,32,447,75),("c7","fp16",3,32,447,75),("c3","fp16",2,64,16384,1500),("c6","fp32",2,32,6144,16000)],
"gate":[("c3h","fp16",2,64,16384,1500),("c3f","fp32",2,64,16384,1500),("c6s","fp32",2,32,2048,16000),("c6l","fp32",2,32,6144,16000)],
"medium":[("c6a","fp32",2,32,2048,4096),("c6b","fp32",2,32,6144,4096)],
"high":[("c6s","fp32",2,32,2048,16000),("c6l","fp32",2,32,6144,16000)],
"edge":[("c3h","fp16",2,64,16384,1500),("c3f","fp32",2,64,16384,1500)],
"cluster":[("cluster","fp32",2,8,16384,10000)],
"small":[("c1","fp32",3,32,447,75),("c7","fp16",3,32,447,75),("c8single","fp16",2,8,448,20),("c2single","fp32",2,8,448,20)],
"smoke":[("c3h","fp16",2,64,16384,1500)],
"batch":[("c2batch","fp32",2,8,448,20),("c8batch","fp16",2,8,448,20)],
"repair":[("c6s","fp32",2,32,2048,16000),("c6l","fp32",2,32,6144,16000)],
"visits":[("visit3","fp16",2,64,8192,1210),("visit4","fp32",2,64,20480,25600),
          ("visit5","fp16",3,64,61440,5100),("visit6","fp32",2,32,6144,51200)],
}
shapes=modes[mode]
script=r"""
set -eo pipefail
exec 9>/root/rb/ab24-device.lock
flock -x 9
export LD_LIBRARY_PATH=/usr/local/Ascend/driver/lib64:/usr/local/Ascend/driver/lib64/common:/usr/local/Ascend/driver/lib64/driver
source /usr/local/Ascend/ascend-toolkit/set_env.sh >/dev/null 2>&1
save_ld=$LD_LIBRARY_PATH
S=/root/rb/bin
V=/root/rb/inst/CANDIDATE
if ! [ -f "$V/install/vendors/customize/op_api/lib/libcust_opapi.so" ]; then
  run=$(find "$V/proj/build_out" -maxdepth 1 -name '*.run' | head -1)
  test -f "$run"
  bash "$run" --quiet --nox11 --install-path="$V/install" > "$V/logs/install_ab.log" 2>&1
fi
while read tag dt d k n m rad; do
  B=/root/rb/bins/ab24_${tag}_${dt}_${n}_${m}_${k}_${rad}
  if ! [ -s "$B/ref.bin" ]; then
    mkdir -p "$B"
    if [[ $tag == cluster ]]; then
      python3 "$S/cluster24.py" "$B"
    elif [[ $tag == *batch ]]; then
      python3 "$S/batch24.py" "$tag" "$dt" "$rad" "$B"
    else
      python3 "$S/oracle_x.py" "$m" "$k" "$n" "$d" "$rad" "$B" "$dt"
    fi
  fi
  test "$(cat "$B/r.txt")" = "$rad"
  for variant in SEQUENCE; do
    I=/root/rb/inst/$variant/install/vendors/customize
    export ASCEND_CUSTOM_OPP_PATH=$I
    export LD_LIBRARY_PATH=$I/op_api/lib:/usr/local/Ascend/cann-9.0.0/aarch64-linux/lib64:$save_ld
    rc=0
    driver=driver2
    if [[ $tag == *batch ]]; then driver=driver24; fi
    line=$(timeout 40s "$S/$driver" "$m" "$k" "$n" "$d" "$rad" 40 "$B" "$dt" 2>&1) || rc=$?
    printf '%s %s %s\n%s\n' "$tag" "$rad" "$variant" "$line"
    if ! [[ $rc == 0 && "$line" == *"rc=0 verify=PASS mismatches=0/"* && "$line" =~ kernel_us[[:space:]]median=[0-9]+\.[0-9]+ ]]; then
      bad=1
    fi
  done
done <<'SHAPES'
LIST
SHAPES
exit ${bad:-0}
"""
rows=[]
for tag,dt,d,k,n,m in shapes:
    radii={"visit3":[.7],"visit4":[.65],"visit5":[.91],"visit6":[.3,1.5]}
    for r in (radii[tag] if mode=="visits" else [.125] if mode=="cluster" else [.126] if mode in ("smoke","all") else [.1,.126,2]):
        rows.append(f"{tag} {dt} {d} {k} {n} {m} {r:g}")
seq="CANDIDATE" if mode=="smoke" else "CANDIDATE CANDIDATE" if mode in ("high","cluster","repair") else "PARENT CANDIDATE CANDIDATE PARENT"
script=script.replace("SEQUENCE",seq).replace("PARENT",base).replace("CANDIDATE",name).replace("LIST","\n".join(rows))
stamp=datetime.now().strftime("%H%M%S")
path=Path(__file__).parent/f"{name}-{mode}-{stamp}.txt"
remote="/root/rb/reports/"+path.stem
launch=f"""cat >{remote}.sh <<'JOB'
{script}
JOB
setsid nohup bash -c 'bash {remote}.sh >{remote}.log 2>&1; echo $? >{remote}.rc' </dev/null >/dev/null 2>&1 &
"""
rc,out,err=cloud.run("bash -s",120,stdin_text=launch)
if rc: raise SystemExit(out+err)
for _ in range(600):
    time.sleep(3)
    try:
        rc,out,err=cloud.run(f"test -f {remote}.rc && cat {remote}.rc",20)
        if rc: continue
        result=int(out.strip())
        rc,out,err=cloud.run(f"cat {remote}.log",60)
        if rc: continue
    except (OSError,EOFError,cloud.paramiko.SSHException):
        continue
    path.write_text(out+"\n"+err+f"\nRC={result}\n",encoding="utf8")
    print(path,result,flush=True)
    sys.exit(result)
raise SystemExit("Cloud result remains at "+remote)

