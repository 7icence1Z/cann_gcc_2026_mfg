import pathlib, sys
sys.path.insert(0, str(pathlib.Path(r"D:\cann_gcc_2026_mfg\build")))
import _devlab
raw = pathlib.Path(r"D:\cann_gcc_2026_mfg\build\scratch_grid\hdr.sh").read_bytes()
print(_devlab.put_bytes(raw, "/workspace/dsh/sg/hdr.sh").get("bytes"))
r = _devlab.sh("bash /workspace/dsh/sg/hdr.sh", timeout=300)
print(r.get("out") or "")
print((r.get("err") or "")[:600])
