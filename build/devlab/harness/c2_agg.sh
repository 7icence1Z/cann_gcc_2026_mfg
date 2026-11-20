#!/bin/bash
# c2 — aggregate the round-robin sweeps: per (tag,[variant]) min over passes
set +e
S=/workspace/dsh/c2
echo "== date =="; date
echo "== done flags =="
for f in sweep.done sweep2.done stage_all.done ab.done; do printf '%-16s %s\n' "$f" "$([ -f $S/$f ] && echo YES || echo no)"; done
echo "== stage progress =="; cat $S/logs/stage.progress 2>&1
echo "== build rc =="; grep -h BUILD_RC $S/logs/build_*.log 2>/dev/null | tail -6
echo "== installs =="; for V in wv1 wvoff wvu wv64; do printf '%-6s %s\n' $V "$(ls -l /workspace/dsh/variants/$V/install/vendors/customize/op_api/lib/libcust_opapi.so 2>&1 | awk '{print $5}')"; done
echo
if [ -f $S/ab.tsv ]; then
echo "===== AB  (min over passes per variant x tag) ====="
echo "tag      variant      min_us     p10_us ver   md5_8    lib"
awk -F'\t' 'NR==1{next} {k=$4"|"$2; if(!(k in m)||$14+0<m[k])m[k]=$14+0; if(!(k in p)||$15+0<p[k])p[k]=$15+0; v[k]=$10; l[k]=$17; md[k]=$3} END{for(k in m){split(k,a,"|"); printf "%-8s %-10s %10.3f %10.3f %-5s %-8s %s\n",a[1],a[2],m[k],p[k],v[k],substr(md[k],1,8),l[k]}}' $S/ab.tsv | sort
echo
echo "===== AB raw row count: $(wc -l < $S/ab.tsv) ====="
fi
if [ -f $S/sweep2.tsv ]; then
echo "===== SWEEP2 (min over passes per tag) ====="
echo "tag             n   bx    K        r    min_us    p10_us    fill   csum ver"
awk -F'\t' 'NR==1{next} {if(!($2 in m)||$15+0<m[$2])m[$2]=$15+0; if(!($2 in p)||$16+0<p[$2])p[$2]=$16+0; f[$2]=$12; c[$2]=$13; n[$2]=$6; b[$2]=$7; k[$2]=$5; r[$2]=$9; v[$2]=$11} END{for(t in m) printf "%-14s %6s %4s %4s %8s %10.3f %10.3f %7s %6s %s\n",t,n[t],b[t],k[t],r[t],m[t],p[t],f[t],c[t],v[t]}' $S/sweep2.tsv | sort
echo
echo "===== SWEEP1 (min per tag) ====="
echo "tag            n     bx   K        r    min_us    fill   csum ver"
awk -F'\t' 'NR==1{next} {if(!($1 in m)||$14+0<m[$1])m[$1]=$14+0; f[$1]=$11; c[$1]=$12; n[$1]=$5; b[$1]=$6; k[$1]=$4; r[$1]=$8; v[$1]=$10} END{for(t in m) printf "%-14s %6s %4s %4s %8s %10.3f %7s %6s %s\n",t,n[t],b[t],k[t],r[t],m[t],f[t],c[t],v[t]}' $S/sweep.tsv | sort
fi
echo "== procs =="
ps -eo pid,etime,args | grep -E 'c2_ab|c2_sweep|c2_stage|driver3|oracle_c2' | grep -v grep | head
