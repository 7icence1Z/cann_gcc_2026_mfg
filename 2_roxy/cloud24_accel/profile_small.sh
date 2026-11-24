set -eo pipefail
export LD_LIBRARY_PATH=/usr/local/Ascend/driver/lib64:/usr/local/Ascend/driver/lib64/common:/usr/local/Ascend/driver/lib64/driver
source /usr/local/Ascend/ascend-toolkit/set_env.sh >/dev/null 2>&1
saved=$LD_LIBRARY_PATH
root=/root/rb/prof24/$(date +%s)
mkdir -p "$root"
echo "PROFILE_ROOT=$root"
exec 9>/root/rb/ab24-device.lock
for shape in 'c1 fp32 447 75 32 3' 'c7 fp16 447 75 32 3' 'c2batch fp32 448 20 8 2' 'c8batch fp16 448 20 8 2'; do
    read -r tag dt n m k d <<< "$shape"
    for version in v754-densitycells v759-pairstridefix; do
        I=/root/rb/inst/$version/install/vendors/customize
        export LD_LIBRARY_PATH=$I/op_api/lib:$saved ASCEND_CUSTOM_OPP_PATH=$I
        dst=$root/$version/$tag
        mkdir -p "$dst"
        flock -x 9
        rc=0
        msprof --output="$dst" --task-time=on --ai-core=off /root/rb/bin/driver25 "$m" "$k" "$n" "$d" .126 40 "/root/rb/bins/ab24_${tag}_${dt}_${n}_${m}_${k}_0.126" "$dt" 0 0 >"$dst/run.log" 2>&1 || rc=$?
        flock -u 9
        echo "PROFILE $tag $version rc=$rc"
        grep -E 'RUN rc=|verify=|ERROR|ERR[0-9]' "$dst/run.log" | head -10 || true
        test "$rc" = 0 && grep -q 'verify=PASS mismatches=0/' "$dst/run.log" || exit 1
        python3 - "$dst" <<'PY'
import csv, pathlib, sys, statistics
p=pathlib.Path(sys.argv[1])
for name in ('op_summary*.csv','task_time*.csv'):
    for file in p.rglob(name):
        with file.open(encoding='utf-8-sig') as f:
            rows=list(csv.DictReader(f))
        if not rows: continue
        col=next((c for c in rows[0] if 'duration' in c.lower() and 'us' in c.lower()),None)
        vals=[float(r[col]) for r in rows if col and any('radius' in s.lower() for s in r.values() if isinstance(s,str))]
        if len(vals)>=40:
            vals=vals[-40:]
            print(file.name,col,len(vals),'min',min(vals),'median',statistics.median(vals),'max',max(vals),flush=True)
            break
    else: continue
    break
else: raise SystemExit('No device task duration found')
PY
    done
done
