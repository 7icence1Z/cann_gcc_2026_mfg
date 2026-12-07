import json, sys, pathlib
sys.path.insert(0, "tools")
import cannjudge as J
r = J.request("GET", "/api/submissions/6b03b5f785ad43bbe08cdb93")
s = json.dumps(r, ensure_ascii=False, indent=1)
print("LEN", len(s))
# 打印顶层键 + 任何带 error/msg/log/exception 的字段
def walk(o, p=""):
    if isinstance(o, dict):
        for k, v in o.items():
            if isinstance(v, (dict, list)):
                walk(v, p + "/" + k)
            else:
                ks = k.lower()
                if any(t in ks for t in ("err", "msg", "log", "exception", "reason", "detail", "stderr", "note")):
                    print("FIELD %s/%s = %r" % (p, k, v)[:600])
    elif isinstance(o, list):
        for i, v in enumerate(o[:12]):
            walk(v, p + "[%d]" % i)
print("TOP", list(r.keys()) if isinstance(r, dict) else type(r))
walk(r)