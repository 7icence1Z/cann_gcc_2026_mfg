#!/usr/bin/env bash
# Deterministic pre-flight for Radius overnight candidate package.
# This never claims Ascend/NPU success: platform execution is an explicit handoff.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")" && pwd)
cd "$ROOT"
python3 selftest.py
python3 - <<'PY'
import hashlib, json, pathlib, platform, sys, time
root=pathlib.Path('.')
files=sorted(p for p in root.rglob('*') if p.is_file() and p.name not in {'PACKAGE_MANIFEST.json'} and '__pycache__' not in p.parts)
rows=[]
for p in files:
    h=hashlib.sha256(p.read_bytes()).hexdigest()
    rows.append({'path':p.as_posix(),'sha256':h,'bytes':p.stat().st_size})
out={'schema':'radius-overnight-preflight-v1','status':'CPU_REFERENCE_PASS','npu_status':'PENDING_PLATFORM_RUNNER','python':sys.version.split()[0],'platform':platform.platform(),'generated_unix':time.time(),'files':rows}
(root/'PACKAGE_MANIFEST.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')
print('preflight: CPU_REFERENCE_PASS; manifest:',root/'PACKAGE_MANIFEST.json')
print('NPU status: PENDING_PLATFORM_RUNNER (no claim of Ascend compile/timing)')
PY
