#!/usr/bin/env bash
# Fail closed at build/run; gate byte correctness separately using driver artifacts.
set -euo pipefail
if (( $# < 4 )); then
  echo "usage: bash fresh_run.sh CANNAARCH CUSTOM_VENDOR DRIVER_CPP LOG_ROOT [driver args...]" >&2
  exit 64
fi
ah=$(realpath -e "$1"); vendor=$(realpath -e "$2"); source_file=$(realpath -e "$3")
mkdir -p "$4"; root=$(realpath -e "$4"); shift 4
out=$(mktemp -d "$root/radius-run.XXXXXX")
printf 'RUN_DIR=%s\n' "$out"
status=PRECHECK_FAILED
trap 'printf "%s\n" "$status" > "$out/status"' EXIT
for d in "$ah/include" "$ah/lib64" "$vendor/op_api/include" "$vendor/op_api/lib"; do
  [[ -d "$d" ]] || { printf 'missing directory: %s\n' "$d" >&2; exit 66; }
done
lib="$vendor/op_api/lib/libcust_opapi.so"
[[ -f "$source_file" && -f "$lib" ]] || { echo 'source or libcust_opapi.so not found' >&2; exit 66; }
if [[ -n ${PACKAGE_FILE:-} ]]; then
  sha256sum -- "$PACKAGE_FILE" > "$out/package.sha256"
fi
sha256sum -- "$source_file" "$lib" > "$out/inputs.sha256"
printf 'toolkit=%s\nvendor=%s\n' "$ah" "$vendor" > "$out/paths"
printf '%q\n' "$@" > "$out/argv"
cxx=${CXX:-g++}
status=COMPILE_FAILED
if "$cxx" -O2 -std=c++17 -ffp-contract=off "$source_file" -o "$out/driver" \
   "-I$ah/include" "-I$vendor/op_api/include" "-L$vendor/op_api/lib" "-L$ah/lib64" \
   -lcust_opapi -lnnopbase -lascendcl -ldl "-Wl,-rpath,$vendor/op_api/lib" "-Wl,-rpath,$ah/lib64" \
   > "$out/compile.log" 2>&1; then :; else
  rc=$?; tail -20 "$out/compile.log" >&2; exit "$rc"
fi
[[ -x "$out/driver" ]] || { echo 'compiler did not produce an executable' >&2; exit 70; }
sha256sum -- "$out/driver" > "$out/driver.sha256"
export ASCEND_CUSTOM_OPP_PATH="$vendor"
export LD_LIBRARY_PATH="$vendor/op_api/lib:$ah/lib64${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
status=DRIVER_FAILED
if (cd "$out"; ./driver "$@") > "$out/driver.log" 2>&1; then :; else
  rc=$?; tail -20 "$out/driver.log" >&2; exit "$rc"
fi
status=DRIVER_RC0_CORRECTNESS_NOT_CHECKED
cat "$out/driver.log"
