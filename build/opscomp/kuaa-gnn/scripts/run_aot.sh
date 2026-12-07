#!/bin/bash
# AscendOpTest reproducible run for the radius operator (Ascend 950PR).
# Runs the FrameworkLaunch radius wrapper committed under aot/radius/.
#
# Preconditions:
#   1) CANN env sourced (source ${ASCEND_HOME_PATH}/bin/setenv.bash)
#   2) The FrameworkLaunch radius op has been BUILT and DEPLOYED:
#        cd aot/radius && bash build.sh
#        ./build_out/custom_opp_ubuntu_x86_64.run \
#            --install-path=${ASCEND_HOME_PATH}/opp --quiet --install-for-all
#      (build.sh requires ${ASCEND_HOME_PATH} to be set from setenv.bash)
#   3) Python env has numpy + ml_dtypes (pip install ml_dtypes)
#
# Usage: bash scripts/run_aot.sh   (from the ops-gnn repo root)
set -e

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
AOT_DIR="${REPO_ROOT}/aot/radius"
CASE_FILE="${AOT_DIR}/cases/case_Radius.json"
GOLDEN_PY="${AOT_DIR}/cases/custom_radius.py"

# AscendOpTest harness; clone on demand if not present (idempotent).
# Default checkout lives under $HOME/refs; override via AOT_REPO env.
AOT_REPO="${AOT_REPO:-${HOME}/refs/AscendOpTest}"
if [ ! -f "${AOT_REPO}/run_test.py" ]; then
  mkdir -p "$(dirname "${AOT_REPO}")"
  git clone --depth 1 https://gitcode.com/HIT1920/AscendOpTest.git "${AOT_REPO}"
fi

# AscendOpTest loads expect_func by file path via importlib; materialize an
# absolute-path copy of the case file so it resolves from any clone location.
TMP_CASE="$(mktemp "${TMPDIR:-/tmp}/case_radius.XXXXXX.json")"
sed "s#custom_radius.py:radius_golden#${GOLDEN_PY}:radius_golden#" "${CASE_FILE}" > "${TMP_CASE}"

cd "${AOT_REPO}"
rm -rf aclnn_op result.csv
python run_test.py \
  -i "${AOT_DIR}/Radius2.json" \
  -c "${TMP_CASE}" \
  --op-path "${ASCEND_HOME_PATH}/opp/vendors/customize/op_api" \
  --op-type custom
echo "AOT_RUN_DONE rc=$?"
cat result.csv
rm -f "${TMP_CASE}"
