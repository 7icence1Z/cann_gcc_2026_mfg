import sys, pathlib
sys.path.insert(0, r"build")
from _v414_putbig import putbig
pairs = [("build/v414_faith/_v414_gen.sh", "/workspace/dsh/scripts/_v414_gen.sh"),
         ("build/v414_faith/driver.cpp", "/workspace/dsh/harness/v414-faith/driver.cpp")]
for lp, rp in pairs:
    r = putbig(lp, rp)
    print("put", lp, r.get("bytes"))
