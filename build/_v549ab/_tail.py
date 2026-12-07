import importlib.util
import io
import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8")
H = pathlib.Path(__file__).parent
spec = importlib.util.spec_from_file_location("ub", str(H / "ub.py"))
ub = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ub)

remote = sys.argv[1]
pat = sys.argv[2] if len(sys.argv) > 2 else "TIMING"
o = ub.sh("cat %s" % remote, 90)["out"]
io.open(H / ("fetch_" + pathlib.Path(remote).name + ".txt"), "w", encoding="utf-8", newline="\n").write(o)
lines = o.split("\n")
print("\n".join([l for l in lines if pat in l or "DONE" in l or "build rc" in l or l.startswith("===")]))
print("--- total lines", len(lines))
