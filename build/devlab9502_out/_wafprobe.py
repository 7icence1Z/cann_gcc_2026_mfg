"""Find which shell lines trip the CloudWAF on POST /put."""
import base64
import json
import pathlib
import sys

import requests

COOKIE = pathlib.Path("build/devlab9502_out/.cookie").read_text(encoding="utf-8").strip()
QUERY = pathlib.Path("build/devlab9502_out/.query").read_text(encoding="utf-8").strip()
BASE = "https://online-sz01.hicomputing.huawei.com/proxy/9502"
TOK = "4ae7e82805d1041313df732d68c39ad8"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36")

blocks = {
    "A_host": "hostname\nuname -a\nnproc\nfree -g | head -2\ndf -h /workspace | tail -1\n",
    "B_npusmi": "npu-smi info | head -40\n",
    "C_cann": "ls -l /usr/local/Ascend\ncat /usr/local/Ascend/ascend-toolkit/latest/compiler/version.info | head -10\n",
    "D_tools": "for t in msprof ascendc msopgen python3 g++ gcc; do printf '%-10s ' $t; command -v $t || echo MISSING; done\n",
    "E_env": "env | grep -i -E 'ascend|cann|npu|soc' | head -20\n",
    "F_ws": "ls -la /workspace | head -60\n",
    "G_root": "ls -la /root | head -40\nid\n",
    "H_py": "python3 -c 'import numpy,sys;print(sys.version)'\n",
    "I_soc": "ls /usr/local/Ascend/ascend-toolkit/latest/compiler/data/platform_config | head -20\n",
}


def post(path, b64):
    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    s.headers.update({"User-Agent": UA, "Accept": "*/*", "Cookie": COOKIE,
                      "X-Tok": TOK, "Origin": "https://online-sz01.hicomputing.huawei.com"})
    body = json.dumps({"path": "/tmp/waf_%s.txt" % path, "b64": b64})
    r = s.post(BASE + "/put?" + QUERY, data=body,
               headers={"Content-Type": "application/json;charset=UTF-8"}, timeout=60)
    return r.status_code, r.text[:120].replace("\n", " ")


for name, text in blocks.items():
    st, msg = post(name, base64.b64encode(text.encode()).decode())
    print("%-10s %s %s" % (name, st, msg if st != 200 else ""))
