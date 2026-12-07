import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import _devlab

probes = {}
probes["fill20k"] = (b"abcdefghij" * 2000)[:20000]
b = pathlib.Path(r'build\v414_faith\radius_faith_a.cpp').read_bytes()
probes["kern_head"] = b[:20000]
mid = len(b) // 2
probes["kern_mid"] = b[mid:mid + 20000]
probes["kern_1k"] = b[:1000]
print("kernel bytes", len(b), "nonascii", sum(1 for c in b if c > 127))
for name, raw in probes.items():
    try:
        r = _devlab.put_bytes(raw, "/workspace/dsh/harness/v414-faith/_pr_" + name + ".bin")
        print(name, len(raw), "OK", r.get("bytes"))
    except Exception as e:
        print(name, len(raw), "FAIL", str(e)[:60])
