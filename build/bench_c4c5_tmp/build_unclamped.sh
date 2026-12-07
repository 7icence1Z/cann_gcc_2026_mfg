python3 - <<'PY'
import pathlib,shutil
r=pathlib.Path('/tmp/bench_c4c5_40aiv/src');shutil.copytree(r/'v2597-c3vec',r/'v2597-unclamped',dirs_exist_ok=True)
p=r/'v2597-unclamped/op_host/radius.cpp';s=p.read_bytes();s=s.replace(b'\n        if (num_cores_aiv > 40) num_cores_aiv = 40;',b'');p.write_bytes(s)
PY
#!/bin/bash
set -u
R=/tmp/bench_c4c5_40aiv
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
source /usr/local/Ascend/ascend-toolkit/set_env.sh
for TAG in v2597-unclamped; do
 SRC=$R/src/$TAG; V=$R/inst/$TAG
 mkdir -p "$V/logs"
 echo "BEGIN $TAG $(date -Iseconds)"
 "$AH/bin/msopgen" gen -i "$R/radius.json" -c ai_core-ascend910b3 -f aclnn -lan cpp -out "$V/proj" -op Radius > "$V/logs/gen.log" 2>&1
 RC=$?; echo "GEN_RC=$RC"; if [ "$RC" -ne 0 ]; then continue; fi
 cp "$SRC"/op_kernel/* "$V/proj/op_kernel/"
 cp "$SRC/op_host/radius.cpp" "$V/proj/op_host/radius.cpp"
 (cd "$V/proj" && bash build.sh) > "$V/logs/build.log" 2>&1
 RC=$?; echo "BUILD_RC=$RC"; if [ "$RC" -ne 0 ]; then tail -60 "$V/logs/build.log"; continue; fi
 "$V/proj/build_out/custom_opp_openEuler_aarch64.run" --quiet --nox11 --install-path="$V/install" > "$V/logs/install.log" 2>&1
 echo "INSTALL_RC=$?"
 grep -inE 'warning:|error:' "$V/logs/build.log" || true
 echo "END $TAG $(date -Iseconds)"
done
