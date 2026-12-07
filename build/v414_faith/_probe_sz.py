import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import _devlab

for n in (11000, 12000, 12288, 12289, 13000, 14000, 16000):
    raw = (b"abcdefghij" * 2000)[:n]
    try:
        r = _devlab.put_bytes(raw, "/workspace/dsh/harness/v414-faith/_sz%d.bin" % n)
        print(n, "OK")
    except Exception as e:
        print(n, "FAIL", str(e)[:24])
