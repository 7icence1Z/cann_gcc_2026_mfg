import pathlib, sys
sys.stdout.reconfigure(encoding="utf-8")
ROOT = pathlib.Path(__file__).resolve().parents[0]
sys.path.insert(0, str(ROOT / "build"))
import _devlab
cmd = "ls -t /workspace/dsh/wr/ab | head -12; echo ===LOG===; tail -60 /workspace/dsh/wr/ab/c3g.log 2>/dev/null; echo ===RAW===; tail -40 /workspace/dsh/wr/ab/c3g.raw.txt 2>/dev/null"
r = _devlab.sh(cmd, 180)
print(r.get("out", ""))
print("--- stderr ---"); print((r.get("err") or "")[:800])