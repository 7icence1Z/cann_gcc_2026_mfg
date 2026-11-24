"""Build a private cloud OPP from the four upload files; pull the compiler verdict."""
import base64
import hashlib
import io
from pathlib import Path
import re
import sys
import tarfile
import time

sys.path.insert(0, str(Path("2_roxy/qianyucloud").resolve()))
import np as cloud
from setup import BOOT, AH

name = sys.argv[1]
assert re.fullmatch(r"v\d+-[a-z0-9-]+", name)
root = Path(__file__).parent / name
buf = io.BytesIO()
with tarfile.open(fileobj=buf, mode="w:gz") as archive:
    for rel in ("op_kernel/radius.cpp", "op_kernel/radius_tiling.h",
                "op_kernel/tiling_key_radius.h", "op_host/radius.cpp"):
        archive.add(root / rel, arcname="src/" + rel)
remote = "/root/rb/inst/" + name
boot = BOOT[BOOT.index("set +e"):]
boot = boot.replace("__ROOT__/reports/boot.progress", '"$V/progress"')
boot = boot.replace('P="$V/progress"', f'P={remote}/progress')
boot = boot[:boot.index('RUN=$(ls')]
boot = boot.replace("__ROOT__", "/root/rb").replace("__VN__", name).replace("__AH__", AH)
md5 = hashlib.md5((root / "op_kernel/radius.cpp").read_bytes()).hexdigest()
launch = f'''set -eo pipefail
mkdir -p {remote}
cd {remote}
base64 -d <<'PAYLOAD' | tar -xz
{base64.b64encode(buf.getvalue()).decode()}
PAYLOAD
echo "{md5}  src/op_kernel/radius.cpp" | md5sum -c -
cat > build-private.sh <<'BUILDSCRIPT'
{boot}
BUILDSCRIPT
setsid nohup bash build-private.sh >compile.out 2>&1 </dev/null &
echo launched-$!
'''
def run(cmd, stdin=None):
    for retry in range(4):
        try:
            return cloud.run(cmd, 120, stdin_text=stdin)
        except (OSError, EOFError, cloud.paramiko.SSHException):
            if retry == 3:
                raise
            time.sleep(2 + retry)

rc, out, err = run("bash -s", launch)
print(out, err, flush=True)
if rc:
    sys.exit(rc)
for _ in range(90):
    time.sleep(4)
    rc, out, err = run(f"tail -3 {remote}/logs/build.log 2>/dev/null || true")
    if "BUILD_RC=" in out:
        print(out, flush=True)
        sys.exit(0 if "BUILD_RC=0" in out else 1)
raise SystemExit("Timed out waiting for compiler")
