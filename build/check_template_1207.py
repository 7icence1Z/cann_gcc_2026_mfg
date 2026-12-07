import json
import sys
sys.path.insert(0, "tools")
import cannjudge as cj

r = cj.request("GET", "/api/problems/6af1ca066bd0f9be379a6c84/template")
print(json.dumps(r, ensure_ascii=False, indent=2)[:8000])
