#!/usr/bin/env bash
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd)
d=$(mktemp -d); trap 'rm -rf -- "$d"' EXIT
mkdir -p "$d/cann/include" "$d/cann/lib64" "$d/vendor/op_api/include" "$d/vendor/op_api/lib" "$d/logs"
touch "$d/vendor/op_api/lib/libcust_opapi.so" "$d/source.cpp"
cat > "$d/cc" <<'MOCK'
#!/usr/bin/env bash
set -euo pipefail
echo mock
a=''
while (($#)); do
  if [[ $1 == -o ]]; then a=$2; break; fi
  shift
done
if [[ ${MODE:-} == compile-error ]]; then echo "forced compile failure"; exit 7; fi
if [[ ${MODE:-} == no-exe ]]; then exit 0; fi
printf '%s\n' '#!/bin/bash' 'printf "%s\n" "8.315 us"; touch marker' 'exit "${DRIVER_RC:-0}"' > "$a"
chmod +x "$a"
MOCK
chmod +x "$d/cc"
export CXX="$d/cc"
invoke() {
  local expected=$1 flag=$2 actual run
  shift 2
  set +e
  "$@" bash "$here/fresh_run.sh" "$d/cann" "$d/vendor" "$d/source.cpp" "$d/logs" 20 64 > "$d/result" 2>&1
  actual=$?
  set -e
  run=$(sed -n 's/^RUN_DIR=//p' "$d/result")
  [[ $actual == "$expected" && $(cat "$run/status") == "$flag" ]]
  if [[ $flag == COMPILE_FAILED ]]; then
    [[ ! -e "$run/marker" && ! -e "$run/driver.log" ]]
  else
    [[ -e "$run/marker" && -e "$run/driver.sha256" ]]
  fi
  printf 'PASS %s rc=%s\n' "$flag" "$actual"
}
# A good prior run creates a driver; neither compile failure may reuse it.
invoke 0 DRIVER_RC0_CORRECTNESS_NOT_CHECKED env
invoke 7 COMPILE_FAILED env MODE=compile-error
invoke 70 COMPILE_FAILED env MODE=no-exe
invoke 9 DRIVER_FAILED env DRIVER_RC=9
[[ $(find "$d/logs" -mindepth 1 -maxdepth 1 -type d | wc -l) == 4 ]]
echo 'PASS fresh directories and manifests; no fake device/correctness claim'
