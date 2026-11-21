import json
import pathlib
import sys

sys.path.insert(0, "build")
import _devlab

S = pathlib.Path(".secret")
print("info:", (S / "agent_info.json").read_text(encoding="utf-8"))
ses = (S / "webide_session.txt")
print("cookie len", len(ses.read_text(encoding="utf-8").strip()), "mtime", ses.stat().st_mtime)
try:
    r = _devlab.ping()
    print("PING OK", json.dumps(r)[:300])
except Exception as exc:  # noqa: BLE001
    print("PING FAIL:", str(exc)[:600])
