import pathlib
import shutil

src = pathlib.Path("ops/radius/v2625-batch-contract")
dst = pathlib.Path("devlab_tmp/v2633-gt-datacopy")
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src, dst)

kpath = dst / "op_kernel" / "radius.cpp"
text = kpath.read_text(encoding="utf-8")

# Replace raw __gm__ int64_t* px/py reads in Process() with GlobalTensor + DataCopy to UB (when len <= 1024)
# and pass UB-cached int64_t pointers (or fallback gm) via a small UB copy into stack/UB buffer!
# Even simpler & cleaner: in Process(), copy ptr_x (up to 1024 int64) and ptr_y (up to 1024 int64)
# from GM to LocalTensor<int64_t> via DataCopy, then read via GetValue!
# Let's check RadiusCoreArgs and Process() in v2625 first.
print("lines:", len(text.splitlines()))
for i, line in enumerate(text.splitlines(), 1):
    if "class KernelRadius" in line or "void Process()" in line or "args_.px" in line:
        print(f"L{i}: {line}")
