import pathlib, sys, json, base64
sys.path.insert(0, "build")
import _devlab
cases = [
    ("plain echo",        "echo hi"),
    ("with semicolon",    "echo a; echo b"),
    ("with pipe",         "echo a | cat"),
    ("uname -a",          "uname -a"),
    ("npu-smi",           "npu-smi info"),
    ("ls /usr/local",     "ls /usr/local/Ascend"),
    ("cat file",          "cat /etc/os-release"),
    ("b64 decode pipe",   "echo aGkgdGhlcmU= | base64 -d"),
]
for label, cmd in cases:
    try:
        r = _devlab.sh(cmd, timeout=30)
        out = (r.get("out") or "").strip().replace("\n"," / ")[:70]
        print("  %-18s rc=%-3s %s" % (label, r.get("rc"), out))
    except Exception as e:
        print("  %-18s BLOCKED: %s" % (label, str(e)[:80]))
